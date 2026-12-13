"""CLI for the episode narration worker."""
import argparse
import json
import logging

def main():
    from scripts.run_episode_narration import run
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard","reference","transcript","model","output","digest"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--qualification")
    parser.add_argument("--sequential",action="store_true")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.storyboard,a.reference,a.transcript,a.model,a.output,a.digest,
                         apply=a.apply,qualification=a.qualification,sequential=a.sequential),indent=2))

