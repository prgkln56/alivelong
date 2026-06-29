import asyncio
import difflib
import shlex
from typing import List, Tuple
import sys


def _read_lines(filepath: str) -> List[str]:
    with open(filepath) as f:
        return [line.rstrip("\n") for line in f.readlines()]


# if any requirements are cahnged then install that requirement
async def lines_differnce(file1, file2):
    lines1 = _read_lines(file1)
    lines2 = _read_lines(file2)
    diff = difflib.unified_diff(
        lines1, lines2, fromfile=file1, tofile=file2, lineterm="", n=0
    )
    lines = list(diff)[2:]
    added = [line[1:] for line in lines if line[0] == "+"]
    removed = [line[1:] for line in lines if line[0] == "-"]
    additions = [i for i in added if i not in removed]
    removedt = [i for i in removed if i not in added]
    return additions, removedt


async def runcmd(cmd: str) -> Tuple[str, str, int, int]:
    args = shlex.split(cmd)
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await process.communicate()
    return (
        stdout.decode("utf-8", "replace").strip(),
        stderr.decode("utf-8", "replace").strip(),
        process.returncode,
        process.pid,
    )


async def update_requirements(main , test):
    a, r = await lines_differnce(main, test)
    try:
        for i in a:
            await runcmd(f"pip install {i}")
            print(f"Succesfully installed {i}")
    except Exception as e:
        print(f"Error while installing requirments {str(e)}")


loop = asyncio.get_event_loop()
loop.run_until_complete(update_requirements(sys.argv[1] , sys.argv[2]))
loop.close()
