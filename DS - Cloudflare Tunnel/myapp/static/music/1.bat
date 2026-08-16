@echo off
chcp 65001 >nul
echo 正在删除当前目录及子目录下的所有 .flac 和 .ogg 文件...
del /s /q *.flac *.ogg 2>nul
echo 删除完成！
pause