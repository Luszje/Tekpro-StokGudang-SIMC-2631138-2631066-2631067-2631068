# Salin ke konfigurasi WSGI PythonAnywhere dan ubah USERNAME.
import os
import sys
project = '/home/USERNAME/gudang_simple'
sys.path.insert(0, project)
os.environ['HTTPS_ONLY'] = '1'
from app import app as application
