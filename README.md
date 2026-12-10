# Zuqui's — Sistema contable e inventario

[![CI](https://github.com/LuChM27/zuquis/actions/workflows/ci.yml/badge.svg)](https://github.com/LuChM27/zuquis/actions/workflows/ci.yml)

Sistema web propio de Zuqui's Repostería: punto de venta, caja con arqueo, inventario por lotes con costeo PEPS, recetas, compras, producción, encargos con abonos, domicilios, gastos y reportes.

- [Especificación](docs/especificacion.md): requerimientos (RF, RNF, RN), modelo de datos, API, interfaz.
- [Mockups](docs/mockups/README.md): referencia visual obligatoria; el frontend los recrea tal como están.
- [Plan general](docs/PLAN.md): fases, entregables, pruebas, decisiones abiertas.
- [Instalación en el PC del local](docs/instalacion.md): instalador de Windows, actualización y cómo publicar una versión (`instalador/publicar.ps1`).
- Trabajo pendiente: [issues](https://github.com/LuChM27/zuquis/issues) agrupados por [milestone](https://github.com/LuChM27/zuquis/milestones) (Fase 0 a Fase 6). Antes de empezar, revisar las decisiones abiertas en #1 (contador) y #2 (huecos del modelo de datos).

## Instalar en el PC del local

Basta con el instalador. No hay que instalar nada antes: ni Docker, ni Python, ni Node, ni
PostgreSQL, porque el instalador los trae todos.

**Lo que debe tener el PC:**

- Windows 10 u 11 de 64 bits y un usuario con permisos de administrador.
- La impresora POS con su controlador de Windows instalado, si ya se va a usar (debe aparecer
  en Configuración → Bluetooth y dispositivos → Impresoras). Se puede conectar después.
- La red del local (Wi-Fi o cable) marcada como **privada** (Configuración → Red e Internet →
  la red → Tipo de perfil de red → Privada). Si queda como pública, los celulares no pueden entrar.

**Pasos:**

1. Descarga `ZuquisInstalador-<versión>.exe` desde la
   [última versión](https://github.com/LuChM27/zuquis/releases/latest).
2. Ábrelo. Windows muestra «Windows protegió su PC» porque el instalador no va firmado: haz clic
   en **Más información** y luego en **Ejecutar de todas formas**.
3. En el asistente, escribe el nombre, el correo y la clave del administrador. Luego elige la
   impresora (o **Configurar después**) y decide si los celulares entran por internet (HTTPS).
4. Al terminar se abre el navegador con el sistema en `http://localhost`. El sistema arranca solo
   cada vez que se prende el PC.

Para **actualizar**, se baja el instalador de la versión nueva y se abre igual. Antes de cambiar
nada, el instalador respalda la base de datos, y no se pierden ni datos ni configuración. La guía
completa, con desinstalación, problemas frecuentes y cómo publicar una versión, está en
[docs/instalacion.md](docs/instalacion.md).

## Stack

React + Vite + TypeScript (PWA) · FastAPI + Pydantic v2 · PostgreSQL 16 + SQLAlchemy 2 + Alembic · Docker Compose · GitHub Actions.

## Estado

Fase 4: reportes, dashboard y galería de gráficos
