"""Build a tiny controlled negative video without downloading any media."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    file = (a.output / 'no_board.avi').resolve()
    writer = cv2.VideoWriter(str(file), cv2.VideoWriter_fourcc(*'MJPG'), 10, (640, 360))
    if not writer.isOpened():
        raise RuntimeError('Cannot create controlled negative video')
    try:
        for _ in range(80):
            frame = np.full((360, 640, 3), 80, np.uint8)
            cv2.putText(frame, 'NO CHESS BOARD: negative control', (20, 180),
                        cv2.FONT_HERSHEY_SIMPLEX, .8, (240, 240, 240), 2)
            writer.write(frame)
    finally:
        writer.release()
    data = json.loads(Path(__file__).with_name('cases.json').read_text(encoding='utf8'))
    data['local'].append({'id': 'no_board_control', 'source': str(file),
                          'role': 'Synthetic negative control, no board in any frame',
                          'visual_truth': 'no_board', 'tutorial_truth': 'unusable'})
    (a.output / 'cases.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')
    print(a.output / 'cases.json')


if __name__ == '__main__':
    main()
