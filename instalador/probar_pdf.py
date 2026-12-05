"""Prueba de humo del paquete: genera un PDF de 80 mm con el Python y el GTK del instalador.

Uso (desde la carpeta app del paquete, con ZUQUIS_CONFIG apuntando a un zuquis.ini con GTK_DIR):
    ..\\python\\python.exe ..\\scripts\\probar_pdf.py
"""

import sys

from app.shared.pdf import html_a_pdf, pagina, pdf_disponible

if not pdf_disponible():
    sys.exit("PDF no disponible: WeasyPrint no encontró GTK/Pango.")
datos = html_a_pdf(pagina("80mm", "<h1>Zuqui's</h1><p>Prueba de impresión · ñandú $1.000</p>"))
if not datos.startswith(b"%PDF"):
    sys.exit("El PDF generado no es válido.")
print(f"PDF OK ({len(datos)} bytes)")
