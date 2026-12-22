"""데이터를 새로 받고(fetch) 사이트를 만들어(build) gh-pages 가지에 올린다.
python deploy.py           # 받기 + 만들기 + 올리기
python deploy.py --no-fetch  # 지금 데이터로 만들기 + 올리기
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REMOTE = 'https://github.com/wevva/bumbim.git'


def run(*cmd, cwd=HERE, check=True):
    return subprocess.run(cmd, cwd=cwd, check=check, capture_output=True, text=True, encoding='utf-8')


def main():
    env = dict(os.environ, SITE_URL='https://wevva.github.io/bumbim', PYTHONIOENCODING='utf-8')
    if '--no-fetch' not in sys.argv:
        r = subprocess.run([sys.executable, '-X', 'utf8', 'fetch.py'], cwd=HERE, env=env, capture_output=True, text=True, encoding='utf-8')
        print(r.stdout.strip()[-400:]); print(r.stderr.strip()[-400:], file=sys.stderr)
    subprocess.run([sys.executable, '-X', 'utf8', 'build.py'], cwd=HERE, env=env, check=True)
    tmp = tempfile.mkdtemp(prefix='bumbim_pages_')
    try:
        run('git', 'init', '-q', '-b', 'gh-pages', cwd=tmp)
        run('git', 'config', 'user.name', 'wevva', cwd=tmp)
        run('git', 'config', 'user.email', '59347114+wevva@users.noreply.github.com', cwd=tmp)
        shutil.copytree(os.path.join(HERE, 'dist'), tmp, dirs_exist_ok=True)
        run('git', 'add', '-A', cwd=tmp)
        run('git', 'commit', '-q', '-m', 'site update', cwd=tmp)
        run('git', 'push', '-q', '-f', REMOTE, 'gh-pages', cwd=tmp)  # 사이트 가지는 매번 새로 덮어씀(기록 불필요)
        print('배포 완료')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
