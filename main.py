"""ASTRAL AGE entrypoint (make.fun program/v1, standard library only).

The video was made beforehand by generate_video.py in this repository
(60 s vertical MP4, painted procedurally + synthesised score). The judge
sees the sheet of 8 stills, keyframes.jpg, made from video.mp4 with the
exact commands in the competition rules. This program hands that sheet in:
it copies keyframes.jpg to /output/entry.png and prints that path.
"""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"),
                       "entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.copyfile(os.path.join(HERE, "keyframes.jpg"), out)
    print(out)


if __name__ == "__main__":
    main()
