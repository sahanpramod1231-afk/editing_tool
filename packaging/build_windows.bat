@echo off
rem Run from the project root in an activated venv
pyinstaller --noconfirm --windowed --name RivoStudio --collect-all customtkinter --collect-all tkinterdnd2 --hidden-import PIL._tkinter_finder main.py
