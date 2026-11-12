"""Extract timestamp-labelled previews for selecting an offline analysis interval."""
import argparse
from pathlib import Path


def main():
    import av
    from PIL import Image, ImageDraw
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--times', type=float, nargs='+', required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sheet = Image.new('RGB', (1280, ((len(args.times)+1)//2)*390), '#161616')
    with av.open(str(args.video)) as container:
        stream = container.streams.video[0]
        zero = float((stream.start_time or 0)*stream.time_base)
        for index, target in enumerate(args.times):
            container.seek(int((target+zero)/stream.time_base),stream=stream,backward=True)
            for frame in container.decode(video=0):
                if frame.pts is not None and float(frame.pts*frame.time_base)-zero >= target:
                    break
            else:
                raise ValueError('Requested frame missing')
            actual = float(frame.pts*frame.time_base)-zero
            image = frame.to_image()
            image.save(args.output/f'{int(target):04d}.jpg',quality=95)
            x,y = (index%2)*640,(index//2)*390
            sheet.paste(image.resize((640,360)),(x,y+30))
            ImageDraw.Draw(sheet).text((x+8,y+8),f'{int(actual//60):02d}:{actual%60:06.3f}',fill='white')
    sheet.save(args.output/'contact.jpg',quality=94)


if __name__ == '__main__':
    main()
