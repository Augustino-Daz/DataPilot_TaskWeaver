"""Install the pinned upstream framework in a local folder, without API keys."""
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parent
COMMIT="d44ddef23f90059fb17999d3095db4240e98f955"
target=ROOT/"_vendor"/"TaskWeaver"

def main():
    if not target.exists():
        target.parent.mkdir(exist_ok=True)
        subprocess.run(["git","clone","https://github.com/microsoft/TaskWeaver.git",str(target)],check=True)
    subprocess.run(["git","-C",str(target),"checkout",COMMIT],check=True)
    subprocess.run([sys.executable,"-m","pip","install","-r",str(ROOT/"requirements-taskweaver.txt")],check=True)
    print("Đã cài TaskWeaver tại",target)
    print("Tiếp theo: chạy python -m streamlit run app.py và nhập Gemini API key.")

if __name__=="__main__": main()
