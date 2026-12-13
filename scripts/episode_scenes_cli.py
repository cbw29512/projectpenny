"""Command line for private episode scene production."""
import argparse
import json
import logging

def main():
    from scripts.run_episode_scenes import run
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard","directions","opening","originals","reviews","batch","first","second",
                 "narration","captions","whisper","mlx","checkpoint","mpt","mpt_python","output"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--successor",action="store_true",help="Render all scenes from a new v2 direction; reuse only the verified master reference")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(**vars(a)),indent=2))

