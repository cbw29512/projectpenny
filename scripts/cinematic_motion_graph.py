"""Native Wan 2.2 image-to-video candidate; no partner or cloud nodes."""
import logging

logger = logging.getLogger(__name__)
UNET = "wan2.2_ti2v_5B_fp16.safetensors"
CLIP = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
VAE = "wan2.2_vae.safetensors"
WIDTH, HEIGHT, FRAMES, FPS = 1280, 704, 121, 24
MOTION = {
    "01-bedroom": "Maya wakes, blinks naturally and lifts her phone. Curtains move gently in morning air.",
    "02-phone": "Her thumb moves toward the phone screen and pauses. Subtle breathing and focus change.",
    "03-hesitation": "Her brows tighten, her thumb stops, and her eyes lift with dawning confusion.",
    "04-sweater": "A hand slowly slides the drawer open to reveal the folded sweater, natural contact and fabric.",
    "05-realization": "Maya looks up from her phone, eyes widen slightly, expression settles into concern.",
    "06-city": "Commuters walk naturally, several pause to look at their phones, traffic moves in the background.",
}


def workflow(shot, input_name, prefix, seed):
    try:
        if shot["id"] not in MOTION or type(seed) is not int or not 0 <= seed < 2**64:
            raise ValueError("Unsupported motion shot or seed")
        positive = (shot["prompt"] + ". " + MOTION[shot["id"]] + " Camera: "
                    + shot["motion"] + ". Preserve the supplied image's art style, "
                    "character identity, wardrobe and environment. Continuous natural motion.")
        def node(kind, **inputs):
            return {"class_type": kind, "inputs": inputs}
        return {
            "1": node("UNETLoader", unet_name=UNET, weight_dtype="default"),
            "2": node("CLIPLoader", clip_name=CLIP, type="wan", device="default"),
            "3": node("VAELoader", vae_name=VAE),
            "4": node("ModelSamplingSD3", model=["1", 0], shift=8),
            "5": node("CLIPTextEncode", clip=["2", 0], text=positive),
            "6": node("CLIPTextEncode", clip=["2", 0],
                      text="flicker, face morphing, identity drift, deformed hands, "
                           "extra limbs, frozen pose, jitter, text, watermark, blurry details"),
            "7": node("LoadImage", image=input_name),
            "8": node("Wan22ImageToVideoLatent", vae=["3", 0], start_image=["7", 0],
                      width=WIDTH, height=HEIGHT, length=FRAMES, batch_size=1),
            "9": node("KSampler", model=["4", 0], positive=["5", 0], negative=["6", 0],
                      latent_image=["8", 0], seed=seed, steps=30, cfg=5,
                      sampler_name="uni_pc", scheduler="simple", denoise=1.0),
            "10": node("VAEDecode", samples=["9", 0], vae=["3", 0]),
            "11": node("CreateVideo", images=["10", 0], fps=FPS),
            "12": node("SaveVideo", video=["11", 0], filename_prefix=prefix,
                       format="auto"),
        }
    except Exception:
        logger.exception("Motion graph refused")
        raise


def preflight(graph, request):
    """Reject missing native nodes, model files or incompatible input schemas."""
    try:
        for node in graph.values():
            kind, inputs = node["class_type"], node["inputs"]
            schema = request("/object_info/" + kind)[kind]["input"]
            required = schema.get("required", {})
            optional = schema.get("optional", {})
            if set(required) - set(inputs):
                raise ValueError(f"Node {kind} requires unsupported inputs")
            for key, value in inputs.items():
                definition = required.get(key, optional.get(key))
                if definition is None:
                    raise ValueError(f"Node {kind} does not support {key}")
                if isinstance(value, str) and isinstance(definition[0], list):
                    if value not in definition[0]:
                        raise ValueError(f"Node {kind}: unavailable {key}={value}")
    except Exception:
        logger.exception("Motion preflight failed; no generation submitted")
        raise
