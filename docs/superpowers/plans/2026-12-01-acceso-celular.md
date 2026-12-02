# Acceso desde el celular con QR — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Un QR en el PC abre el sistema en el celular por la red del local; varias sesiones a la vez quedan probadas.

**Architecture:** `GET /sistema/acceso` (autenticado) devuelve solo las IPv4 privadas del PC. El navegador arma `http://ip:puerto` y dibuja el QR con `qrcode`. El QR se ve en la sección Celulares de Configuración y en un botón de la barra lateral.

**Tech Stack:** FastAPI, React, `qrcode` (npm), Playwright.

**Spec:** `docs/superpowers/specs/2026-12-01-acceso-celular-design.md`

## Global Constraints
- El endpoint exige uno de `config.editar` o `caja.abrir`, responde con `Cache-Control: no-store` y devuelve solo IPv4 privadas: 10.0.0.0/8, 172.16.0.0/12 y 192.168.0.0/16. Nunca devuelve nombres de equipo, nombres de interfaz ni MAC.
- La IP de quien llama se sigue tomando de `request.client.host`; ningún encabezado la reemplaza.
- Todo texto visible va en español del local.

## Review Focus
1. **PC con VPN, adaptador virtual (VirtualBox o Docker) o IP pública:** no se publican direcciones públicas, y la principal va primero.
2. **PC sin red:** el endpoint devuelve una lista vacía y la UI dice qué hacer.
3. **Mesero en el celular:** no ve el botón ni la sección.
4. **El PC abrió el sistema como `localhost`:** el enlace usa la IP y el mismo puerto, nunca `localhost`.

---

### Task 1: Endpoint de direcciones
**Files:** Create `backend/app/modules/sistema/{__init__,red,router}.py`; Modify `backend/app/main.py`; Test `backend/tests/test_acceso_celular.py`

**Produces:**
- `red.privadas(candidatas: list[str], principal: str | None) -> list[str]`: filtra a IPv4 privadas, sin repetir, con la principal primero.
- `red.direcciones() -> list[str]`: junta la principal (socket UDP hacia `10.255.255.255:1`, sin enviar nada) con `socket.getaddrinfo(socket.gethostname(), None, AF_INET)` y llama a `privadas`.
- Router `GET /sistema/acceso` → `{"direcciones": [...]}`.

- [ ] **Tests:**
  - `test_solo_privadas_y_principal_primero`: `privadas(["8.8.8.8","127.0.0.1","192.168.1.20","10.0.0.5","169.254.1.1","172.20.0.2","192.168.1.20"], "10.0.0.5") == ["10.0.0.5","192.168.1.20","172.20.0.2"]`.
  - `test_principal_publica_no_se_publica`: con `principal="200.1.1.1"` y candidatas `["192.168.1.20"]`, el resultado es `["192.168.1.20"]`.
  - `test_endpoint_exige_permiso`: un mesero recibe 403 y un cajero 200.
  - `test_endpoint_sin_cache`: el encabezado `Cache-Control` es `no-store` y la respuesta tiene la forma `{"direcciones": [...]}`.
  - `test_sin_red_lista_vacia`: con `red.direcciones` parcheado a `[]`, la respuesta es `{"direcciones": []}`.
- [ ] Correr: FAIL. Implementar. Correr: PASS. Commit `feat(acceso): dirección del PC en la red local para el QR (#65)`.

### Task 2: QR en Configuración y en la barra lateral
**Files:** Create `frontend/src/components/QrCelular.tsx`, `frontend/src/components/QrCelular.test.tsx`, `frontend/src/pages/configuracion/Celulares.tsx`; Modify `Configuracion.tsx` (sección `celulares`, `config.editar`), `layout/BarraLateral.tsx` (botón con ícono `QrCode`, `aria-label="Conectar celular"`, visible con `config.editar` o `caja.abrir`); `npm i qrcode @types/qrcode`.

**Produces:**
- `enlaceCelular(ip: string, ubicacion: { protocol: string; port: string }): string` → `http://ip:puerto/`. Sin puerto queda sin `:`.
- `<QrCelular />`:
  - consulta `/sistema/acceso`;
  - dibuja el QR de la principal como `<img alt="Código QR para abrir el sistema en el celular">`, con un data URL de `qrcode.toDataURL`;
  - muestra el enlace escrito;
  - lista las otras direcciones;
  - muestra el aviso de la red del personal y el de la reserva de IP;
  - si no hay direcciones, dice: "Este PC no está conectado a una red: conéctalo al wifi o al cable del local".
- `Celulares.tsx` = `QrCelular` + los pasos para Android y para iPhone.

- [ ] **Tests:**
  - `enlaceCelular('192.168.1.20', {protocol:'http:', port:'5173'}) === 'http://192.168.1.20:5173/'`, y sin puerto `'http://192.168.1.20/'`.
  - Componente:
    - con `['192.168.1.20','10.0.0.5']` muestra la imagen del QR, el texto `http://192.168.1.20:` y "10.0.0.5" entre las otras;
    - con `[]` muestra el aviso de sin red;
    - siempre muestra "red del personal".
  - En el test de `Configuracion`: la sección "Celulares" aparece con `config.editar`.
- [ ] Correr: FAIL, implementar, PASS. Correr también vitest completo, `tsc -b` y lint. Commit `feat(acceso): QR para abrir el sistema en el celular (#65)`.

### Task 3: Guía
**Files:** Create `docs/celulares.md`.

- [ ] **Contenido:**
  - conectar un celular con el QR;
  - agregar el acceso a la pantalla de inicio (Android e iPhone);
  - reservar la IP del PC en el router (pasos generales con DHCP reservation, con los nombres comunes "Reserva de IP" y "IP estática por MAC");
  - separar la red del personal de la de clientes (red de invitados);
  - lo que no funciona por HTTP: compartir el PDF y el modo sin conexión;
  - `COOKIE_SECURE=false` en la instalación del local.
- [ ] Commit `docs(acceso): guía para conectar celulares en el local (#65)`.

### Task 4: Dos sesiones a la vez (e2e)
**Files:** Create `frontend/e2e/sesiones.spec.ts`.

- [ ] **Prueba:** un test con dos contextos del navegador.
  - **PC:** Desktop Chrome, admin.
  - **Celular:** Pixel 7, usuario mesero creado por la API.
  - **Pasos:**
    1. El celular toma un pedido y el PC vende en Vender.
    2. El celular cobra el pedido.
    3. Los dos recargan la página y siguen dentro (no vuelven a `/ingresar`).
    4. Por la API, `/caja/actual` refleja las dos ventas.
- [ ] Correr: PASS (o corregir lo que falle). Commit `test(acceso): cajero en el PC y mesero en el celular a la vez (#65)`.
