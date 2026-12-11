"""Reference-conditioned Qwen Image Edit 2511 trial, native ComfyUI only."""
import logging

logger = logging.getLogger(__name__)
MODELS = ("qwen_image_edit_2511_bf16.safetensors",
          "qwen_image_edit_2511_fp8mixed.safetensors")
CLIP = "qwen_2.5_vl_7b_fp8_scaled.safetensors"
VAE = "qwen_image_vae.safetensors"
# Physical artwork review exposed errors beyond facial identity.
CORRECTIONS = {
    "02-phone": ("Recompose as an over-the-shoulder close-up from behind Maya. "
                 "Show the smartphone screen with abstract message shapes and her hands. "
                 "Do not retain the original frontal portrait."),
    "03-hesitation": ("Show Maya holding the same smartphone as the reference. "
                      "Her thumb stops above the screen; her expression is uneasy. "
                      "Remove all headphones, laptops, logos and unrelated electronics."),
    "04-sweater": ("Rebuild the shot as a close-up of a normal open wooden dresser drawer "
                   "containing a folded, unworn knitted sweater. Show only Maya's hand "
                   "and teal sleeve at the drawer handle; her body is outside the drawer "
                   "and off camera. Discard the source drawer geometry and worn sweater."),
    "05-realization": ("Show a tight reaction portrait as Maya looks up from the "
                       "smartphone held below her face. She is not making a phone call. "
                       "Her eyes and expression convey sudden concern."),
}
TARGETS = tuple(CORRECTIONS)


def workflow(plan, shot, composition, anchor, model, seed, prefix):
    try:
        if shot["id"] not in TARGETS or model not in MODELS:
            raise ValueError("Unsupported character trial shot or model")
        if type(seed) is not int or not 0 <= seed < 2**64:
            raise ValueError("Invalid trial seed")
        if composition == anchor:
            raise ValueError("Separate composition and identity inputs required")
        prompt = ("Edit image 1; its incorrect visual details must be corrected. "
                  "Make Maya the exact same fictional character as in image 2: "
                  "preserve facial structure, skin tone, hair and wardrobe. "
                  "Image 2 defines the canonical teal clothing, bedroom furniture, "
                  "window, lighting direction and phone. Keep these consistent. "
                  + plan["character"]["description"] + ". " + shot["prompt"]
                  + ". " + CORRECTIONS[shot["id"]]
                  + " " + plan["style"] + ". No text or watermarks. "
                  "Where the correction conflicts with image 1, follow the correction.")
        def node(kind, **inputs):
            return {"class_type": kind, "inputs": inputs}
        refs = {"clip": ["2", 0], "vae": ["3", 0],
                "image1": ["4", 0], "image2": ["5", 0]}
        # Native official template topology, with the non-Lightning 40-step branch.
        return {
            "1": node("UNETLoader", unet_name=model, weight_dtype="default"),
            "2": node("CLIPLoader", clip_name=CLIP, type="qwen_image", device="default"),
            "3": node("VAELoader", vae_name=VAE),
            "4": node("LoadImage", image=composition),
            "5": node("LoadImage", image=anchor),
            "6": node("ModelSamplingAuraFlow", model=["1", 0], shift=3.1),
            "8": node("CFGNorm", model=["6", 0], strength=1.0),
            "9": node("TextEncodeQwenImageEditPlus", prompt=prompt, **refs),
            "10": node("TextEncodeQwenImageEditPlus", prompt="", **refs),
            "11": node("FluxKontextMultiReferenceLatentMethod",
                       conditioning=["9", 0], reference_latents_method="index_timestep_zero"),
            "12": node("FluxKontextMultiReferenceLatentMethod",
                       conditioning=["10", 0], reference_latents_method="index_timestep_zero"),
            "13": node("VAEEncode", pixels=["4", 0], vae=["3", 0]),
            "14": node("KSampler", model=["8", 0], positive=["11", 0], negative=["12", 0],
                       latent_image=["13", 0], seed=seed, steps=40, cfg=4.0,
                       sampler_name="euler", scheduler="simple", denoise=1.0),
            "15": node("VAEDecode", samples=["14", 0], vae=["3", 0]),
            "7": node("SaveImage", images=["15", 0], filename_prefix=prefix),
        }
    except Exception:
        logger.exception("Character reference workflow rejected")
        raise
