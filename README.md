# Zuqui's — Sistema contable e inventario

[![CI](https://github.com/LuChM27/zuquis/actions/workflows/ci.yml/badge.svg)](https://github.com/LuChM27/zuquis/actions/workflows/ci.yml)

Sistema web propio de Zuqui's Repostería: punto de venta, caja con arqueo, inventario por lotes con costeo PEPS, recetas, compras, producción, encargos con abonos, domicilios, gastos y reportes.

- [Especificación](docs/especificacion.md): requerimientos (RF, RNF, RN), modelo de datos, API, interfaz.
- [Mockups](docs/mockups/README.md): referencia visual obligatoria; el frontend los recrea tal como están.
- [Plan general](docs/PLAN.md): fases, entregables, pruebas, decisiones abiertas.
- [Instalación en el PC del local](docs/instalacion.md): instalador de Windows, actualización y cómo publicar una versión (`instalador/publicar.ps1`).
- Trabajo pendiente: [issues](https://github.com/LuChM27/zuquis/issues) agrupados por [milestone](https://github.com/LuChM27/zuquis/milestones) (Fase 0 a Fase 6). Antes de empezar, revisar las decisiones abiertas en #1 (contador) y #2 (huecos del modelo de datos).

## Stack

React + Vite + TypeScript (PWA) · FastAPI + Pydantic v2 · PostgreSQL 16 + SQLAlchemy 2 + Alembic · Docker Compose · GitHub Actions.

## Estado

Fase 4: reportes, dashboard y galería de gráficos
