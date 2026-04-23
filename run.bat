@echo off
echo 正在检查Python环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未安装Python或Python未添加到系统PATH
    echo 请先安装Python 3.7或更高版本
    pause
    exit /b 1
)

echo 正在检查依赖...
pip show PyQt5 >nul 2>&1
if errorlevel 1 (
    echo 正在安装依赖包...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo 依赖安装失败，请手动运行: pip install -r requirements.txt
        pause
        exit /b 1
    )
)

echo 正在启动证件照生成工具...
python id_photo_generator.py
pause
