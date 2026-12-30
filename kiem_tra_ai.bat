@echo off
cd /d "%~dp0"
title Kiem tra AI doc the
echo Kiem tra thu vien AI tren may nay (khong anh huong server).
echo.
powershell -NoProfile -Command "'CPU: ' + (Get-CimInstance Win32_Processor).Name; 'msvcp140.dll: ' + (Get-Item $env:windir\System32\msvcp140.dll -ErrorAction SilentlyContinue).VersionInfo.FileVersion"
python -c "import sys; print('Python:', sys.version)"
python -X faulthandler -c "import onnxruntime as o; print('onnxruntime:', o.__version__, flush=True); [o.InferenceSession('templates_app/mo_hinh_ocr/' + f, providers=['CPUExecutionProvider']) for f in ('det.onnx', 'rec_en.onnx')]; print('KET QUA: AI CHAY DUOC')"
echo Ma thoat: %errorlevel%   (0 = tot)
echo.
echo Chup lai man hinh nay gui cho nguoi phat trien.
pause
