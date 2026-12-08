import argparse
import threading
import webbrowser

import uvicorn

from dashboard.app import create_app


def main():
    parser = argparse.ArgumentParser(description='Run the local ConsentGuard browser evaluation lab')
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--stack-id', type=int, default=170)
    parser.add_argument('--open-browser', action='store_true')
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535 or not 0 <= args.stack_id <= 5743:
        parser.error('Invalid dashboard port or stack identifier')
    reserved = {8000 + args.stack_id*10, 8101 + args.stack_id*10, 8102 + args.stack_id*10}
    if args.port in reserved:
        parser.error('Dashboard port overlaps its service stack')
    url = f'http://127.0.0.1:{args.port}'
    print('ConsentGuard Evaluation Lab: ' + url, flush=True)
    print('Start the live lab in your browser. Ctrl+C stops the dashboard and its owned services.', flush=True)
    if args.open_browser:
        timer = threading.Timer(2, lambda: webbrowser.open(url))
        timer.daemon = True
        timer.start()
    uvicorn.run(create_app(args.stack_id), host='127.0.0.1', port=args.port, access_log=False)


if __name__ == '__main__':
    main()
