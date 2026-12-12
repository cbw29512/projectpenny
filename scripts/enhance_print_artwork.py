"""Create a separate enhanced candidate set, never overwrite reviewed originals."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from uuid import uuid4

from scripts.print_story_contract import load_job, read_record, image_box
from scripts.export_story_interior import checked_assets
from scripts.print_enhancement_graph import workflow, scale_needed, validate_size, MAX_PIXELS, MAX_SIDE
from scripts.local_comfy_client import request, render

logger = logging.getLogger(__name__)


def enhance(jobs,kind,artwork,choices,comfy_workspace,model,output):
    try:
        from PIL import Image
        job,digest=load_job(jobs,kind)
        sources,selection_hash=checked_assets(job,digest,artwork,choices)
        _,source_report_hash=read_record(Path(artwork)/"report.json")
        # Require a locally installed model; never download or choose a fallback.
        info=request("/object_info/UpscaleModelLoader")
        models=info["UpscaleModelLoader"]["input"]["required"]["model_name"][0]
        if model not in models:
            raise ValueError("Requested local enhancement model unavailable")
        workspace=Path(comfy_workspace).resolve(strict=True)
        source_dir=workspace/"input"
        if source_dir.is_symlink() or not source_dir.is_dir():
            raise ValueError("Unsafe ComfyUI input directory")
        root=Path(output)
        root.mkdir(mode=0o700,exist_ok=False)
        run=uuid4().hex
        stage=source_dir/("penny-print-"+run)
        stage.mkdir(mode=0o700,exist_ok=False)
        report={"schema":"penny.story-print-artwork/v1","job_sha256":digest,
                "method":"model_upscale","model":model,"source_report_sha256":source_report_hash,
                "source_selection_sha256":selection_hash,"candidates":[],
                "creative_approved":False,"native_accepted":False,"publication_authorized":False}
        panels={p["asset"]:p for page in job["layout"]["pages"] for p in page["panels"]}
        for asset in job["assets"]:
            key=asset["id"]
            raw,item=sources[key]
            box=image_box(job["layout"],panels[key])
            original=(item["width"],item["height"])
            name=key+"-1"
            if scale_needed(box,*original)<=1:
                final=raw
                dimensions=original
                action="retain_source"
                prompt_id=None
            else:
                # No unbounded 4x graph on already large inputs. The first
                # candidate trial is restricted to <=1536 native dimensions.
                if max(original)>1536:
                    raise ValueError("Source exceeds enhancement trial input limit")
                image=stage/(name+".png")
                image.write_bytes(raw)
                graph=workflow(stage.name+"/"+image.name,model,"penny/print-enhance/"+run+"/"+name)
                (root/(name+".workflow.json")).write_text(json.dumps(graph,indent=2))
                prompt_id,final=render(graph)
                with Image.open(BytesIO(final)) as candidate:
                    if candidate.format!="PNG" or candidate.mode not in ("RGB","L"):
                        raise ValueError("Unexpected enhanced print image format")
                    dimensions=candidate.size
                    validate_size(original,dimensions,box)
                    candidate.load()
                action="enhanced"
            (root/(name+".png")).write_bytes(final)
            report["candidates"].append({"asset":key,"file":name+".png",
                "width":dimensions[0],"height":dimensions[1],
                "sha256":sha256(final).hexdigest(),"source_sha256":item["sha256"],
                "action":action,"prompt_id":prompt_id,
                "requires_perceptual_review":True})
            temp=root/"report.tmp"
            temp.write_text(json.dumps(report,indent=2))
            temp.replace(root/"report.json")
        # Preserve source staging for diagnostic reproducibility and never
        # remove unknown or queued files after an interrupted render.
        return report
    except Exception:
        logger.exception("Print enhancement stopped; preserve source and completed candidates")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("jobs","kind","artwork","choices","comfy_workspace","model","output"):
        parser.add_argument(name)
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(enhance(args.jobs,args.kind,args.artwork,args.choices,
                             args.comfy_workspace,args.model,args.output),indent=2))
