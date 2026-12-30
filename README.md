# ISD Calculator

Aplikasi desktop (Python + PyQt5) untuk menghitung ISD (Inter-Site Distance).

## Persiapan
- Windows
- Python 3
- Git

## Menjalankan dari source

```powershell
git clone https://github.com/muhlisi/isd-calculator.git
cd isd-calculator
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python isd_calculator.py
```

## Build menjadi .exe

Dengan venv aktif:

```powershell
pip install pyinstaller
pyinstaller isd_calculator.spec
```

Hasilnya ada di folder `dist/`.