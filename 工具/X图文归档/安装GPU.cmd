@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
.venv\Scripts\python -m pip install --target "高精度\gpu" --no-deps onnxruntime-gpu==1.24.4 nvidia-cudnn-cu12==9.10.2.21 nvidia-cublas-cu12 nvidia-cuda-runtime-cu12 nvidia-cuda-nvrtc-cu12 nvidia-cufft-cu12 nvidia-curand-cu12
pause
