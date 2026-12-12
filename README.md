# Zuqui's — Sistema contable e inventario

[![CI](https://github.com/LuChM27/zuquis/actions/workflows/ci.yml/badge.svg)](https://github.com/LuChM27/zuquis/actions/workflows/ci.yml)
[![Versión](https://img.shields.io/github/v/release/LuChM27/zuquis?label=versi%C3%B3n)](https://github.com/LuChM27/zuquis/releases/latest)

Sistema web propio de Zuqui's Repostería. Corre en el PC del local y se usa desde ese PC y desde
los celulares del equipo.

## Qué hace

- **Venta y caja:** punto de venta en escritorio y celular, pago mixto, propina, descuentos y
  cortesías con tope por rol, anulación de ventas, apertura y cierre de caja con arqueo, cambio
  rápido de cajero con PIN y comprobante en PDF.
- **Inventario:** insumos con unidades y presentaciones, lotes con costeo PEPS, kardex, mermas,
  ajustes por conteo físico y alertas de stock bajo y por vencer.
- **Carta y producción:** categorías, productos, adiciones, compuestos, recetas versionadas con
  costeo teórico y producción por lote.
- **Compras y gastos:** proveedores, compras con cuentas por pagar, y gastos con categorías PUC,
  compuestos y periódicos.
- **Encargos y domicilios:** encargos con abonos, entrega y cancelación; clientes; domicilios
  con liquidación al domiciliario.
- **Reportes:** dashboard de inicio, reportes por rango de fechas, exportación a Excel y PDF y
  reporte PUC para el contador.
- **Importar desde Excel:** carga inicial o masiva de categorías, productos, adiciones, insumos,
  recetas, clientes y proveedores con una plantilla descargable, con resumen antes de guardar.
- **Impresión:** tickets, cierres y comandas en la impresora POS por USB, con un programa de
  impresión que corre en el PC (también para impresoras sin cuchilla).
- **Celulares:** entran con un código QR desde la red del local o, con el túnel de Cloudflare,
  por HTTPS desde cualquier red; varias sesiones a la vez.
- **Administración:** usuarios, roles y permisos configurables, auditoría, menú agrupado por
  tarea, búsqueda, filtros y orden en todas las listas, y borrar u ocultar registros con
  «Ver dónde se usa».

## Instalar en el PC del local

Basta con el instalador. No hay que instalar nada antes: ni Docker, ni Python, ni Node, ni
PostgreSQL, ni Visual C++, porque el instalador los trae todos.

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

Quedan los accesos directos **Zuqui's**, **Zuqui's - Conectar impresora** y
**Zuqui's - Celulares por internet**. Para entrar desde un celular, usa el botón del código QR en
la barra lateral.

Para **actualizar**, el administrador ve el aviso «Hay una versión nueva» en la barra lateral. Se
baja el instalador de la versión nueva y se abre igual. Antes de cambiar nada, el instalador
respalda la base de datos, y no se pierden ni datos ni configuración. La guía completa, con
desinstalación, problemas frecuentes y cómo publicar una versión, está en
[docs/instalacion.md](docs/instalacion.md).

## Desarrollo

Requisitos: Docker Desktop, Node 22 y Python 3.12+.

```bash
docker compose up -d --build   # PostgreSQL (puerto 5433), API (http://localhost:8000) y pantalla (http://localhost:5173)
docker compose exec api python -m app.cli crear-admin   # usuario administrador inicial
```

| Tarea | Comando |
|---|---|
| Pruebas del backend | `docker compose up -d db`, luego `cd backend && .venv/Scripts/python -m pytest` |
| Pruebas del frontend | `cd frontend && npm test -- --run` |
| Pruebas de extremo a extremo | `cd frontend && npm run e2e` |
| Lint | `ruff check . && ruff format --check .` en `backend`; `npm run lint` en `frontend` |

El `Makefile` tiene estos mismos atajos. El CI de GitHub Actions corre lint, tipos y pruebas en
cada PR y en `main`. El instalador **no** se arma en Actions: se arma, se prueba y se publica
desde el PC de desarrollo con `instalador/publicar.ps1` (ver
[docs/instalacion.md](docs/instalacion.md#para-quien-mantiene-el-sistema-publicar-una-versión)).

| Carpeta | Qué hay |
|---|---|
| `backend/` | API FastAPI, modelos, migraciones Alembic y tareas nocturnas (`python -m app.tareas`) |
| `frontend/` | Pantalla React (PWA) y pruebas de extremo a extremo |
| `agente-impresion/` | [Programa de impresión](agente-impresion/README.md) para la impresora POS |
| `instalador/` | Instalador de Windows (Inno Setup), servicios y scripts de publicación |
| `docs/` | Especificación, plan, mockups y guías |

## Stack

React + Vite + TypeScript (PWA) · FastAPI + Pydantic v2 · PostgreSQL 17 + SQLAlchemy 2 + Alembic ·
Docker Compose para desarrollo · instalador de Windows con Inno Setup y servicios nativos (WinSW)
en el local · túnel de Cloudflare para los celulares · GitHub Actions para el CI.

## Documentación

- [Especificación](docs/especificacion.md): requerimientos (RF, RNF, RN), modelo de datos, API, interfaz.
- [Mockups](docs/mockups/README.md): referencia visual obligatoria; el frontend los recrea tal como están.
- [Plan general](docs/PLAN.md): fases, entregables, pruebas y decisiones abiertas.
- [Instalación en el PC del local](docs/instalacion.md): instalar, actualizar, desinstalar y publicar una versión.
- [Celulares](docs/celulares.md): entrar por QR en la red del local o por internet con HTTPS.
- [Propuesta de cuentas PUC](docs/puc-propuesta.md): pendiente del visto bueno del contador (#1).

## Estado

**Versión 1.0.0**, publicada el 10/12/2026. Las fases 0 a 4 están terminadas y la Fase 5 (salida
a producción) está en curso.

Para cerrar la Fase 5 falta: instalarla en el PC del local, los respaldos automáticos diarios
(#51), la carga inicial, la capacitación y la semana piloto (#52), y el servidor con HTTPS (#53).
La Fase 6 (POS sin conexión, segunda sede, facturación electrónica DIAN, cajón monedero y lector
de códigos) se planea según la operación real. Todo el trabajo pendiente está en los
[issues](https://github.com/LuChM27/zuquis/issues), agrupados por
[milestone](https://github.com/LuChM27/zuquis/milestones).
