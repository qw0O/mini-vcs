"""Sequential reproducible traffic across T1, T2 and T3; intentional 404s."""
import argparse
import time
from urllib.request import urlopen
from urllib.error import HTTPError
import demo


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rounds', type=int, default=6)
    parser.add_argument('--pause', type=float, default=12)
    args = parser.parse_args()
    for i in range(args.rounds):
        demo.main()
        for _ in range(5):
            try:
                urlopen(demo.BASE + '/repos/999999999', timeout=10)
            except HTTPError as exc:
                assert exc.code == 404
            else:
                raise AssertionError('Expected 404')
        print(f'ROUND {i+1}/{args.rounds}: intentional 404 x5', flush=True)
        time.sleep(args.pause)
    print('LOAD PASSED', flush=True)


if __name__ == '__main__':
    main()
