"""Comandos de administración.

python -m app.cli crear-admin --email dueno@zuquis.co --nombre "Nombre" [--clave-stdin]
python -m app.cli conectar-impresora --email dueno@zuquis.co --impresora "POS-80" \
    --ini RUTA --url-api URL
python -m app.cli sincronizar-permisos
python -m app.cli limpiar-idempotencia
python -m app.cli verificar-inventario
python -m app.cli semilla-demo --email dueno@zuquis.co [--lunes 2026-11-09]
python -m app.cli cargar-carta --email dueno@zuquis.co
"""

import argparse
import configparser
import getpass
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import TextIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permisos
from app.core.db import SesionLocal
from app.core.deps import Contexto
from app.core.idempotencia import limpiar_vencidas
from app.core.permisos import CATALOGO
from app.core.seguridad import hashear_clave
from app.demo.semana import SedeConVentas, sembrar_demo
from app.modules.auth.models import Usuario
from app.modules.auth.service import normalizar_email
from app.modules.carta.inicial import cargar_carta_inicial
from app.modules.configuracion.models import Sede
from app.modules.impresion import service as impresion
from app.modules.inventario.tareas import verificar_inventario
from app.modules.usuarios.models import Rol, UsuarioRol
from app.shared.fechas import hoy


def leer_clave(entrada: TextIO) -> str:
    """Una línea de la entrada, sin el salto final: así el instalador pasa la clave sin que
    aparezca en la línea de comandos de ningún proceso."""
    return entrada.readline().rstrip("\r\n")


def registrar_admin(db: Session, email: str, nombre: str, clave: str) -> Usuario:
    """Crea el administrador en todas las sedes activas (sin confirmar la transacción)."""
    if len(clave) < 8:
        sys.exit("La contraseña debe tener al menos 8 caracteres.")
    permisos.sincronizar(db)
    email = normalizar_email(email)
    if db.scalar(select(Usuario).where(Usuario.email == email)):
        sys.exit(f"Ya existe un usuario con el correo {email}.")
    rol = db.scalar(select(Rol).where(Rol.clave_base == "admin"))
    sedes = list(db.scalars(select(Sede).where(Sede.activa)))
    usuario = Usuario(nombre=nombre, email=email, password_hash=hashear_clave(clave))
    db.add(usuario)
    db.flush()
    for sede in sedes:
        db.add(UsuarioRol(usuario_id=usuario.id, rol_id=rol.id, sede_id=sede.id))
    db.flush()
    print(f"Administrador {email} creado en {len(sedes)} sede(s).")
    return usuario


def crear_admin(email: str, nombre: str, clave: str | None) -> None:
    clave = clave or getpass.getpass("Contraseña (mínimo 8 caracteres): ")
    with SesionLocal() as db:
        registrar_admin(db, email, nombre, clave)
        db.commit()


def cargar_carta(db: Session, email: str) -> str:
    """La carta del menú en cada sede activa que no tenga productos ni adiciones (instalador)."""
    usuario = db.scalar(select(Usuario).where(Usuario.email == normalizar_email(email)))
    if usuario is None:
        sys.exit(f"No existe el usuario {email}; créalo con crear-admin.")
    mensajes = []
    for sede in db.scalars(select(Sede).where(Sede.activa).order_by(Sede.creado_en)):
        ctx = Contexto(
            usuario_id=usuario.id, sede_id=sede.id, permisos=frozenset(p.clave for p in CATALOGO)
        )
        cargado = cargar_carta_inicial(db, ctx)
        mensajes.append(
            f"{sede.nombre}: ya tenía carta, no se tocó."
            if cargado is None
            else f"{sede.nombre}: {cargado[0]} productos y {cargado[1]} adiciones cargados."
        )
    return "\n".join(mensajes)


def conectar_impresora(
    db: Session, email: str | None, impresora: str, nombre: str, ruta_ini: Path, url_api: str
) -> None:
    """Conecta el programa de impresión del PC: crea su token a nombre del administrador (sin
    correo, el primero que se creó), en la primera sede, y escribe agente.ini. El token no pasa
    por la pantalla ni por registros."""
    if email:
        consulta = select(Usuario).where(Usuario.email == normalizar_email(email))
    else:
        consulta = (
            select(Usuario)
            .join(UsuarioRol, UsuarioRol.usuario_id == Usuario.id)
            .join(Rol, Rol.id == UsuarioRol.rol_id)
            .where(Rol.clave_base == "admin")
            .order_by(Usuario.creado_en)
            .limit(1)
        )
    usuario = db.scalar(consulta)
    if usuario is None:
        sys.exit(f"No existe el usuario {email or 'administrador'}.")
    sede = db.scalar(select(Sede).where(Sede.activa).order_by(Sede.creado_en))
    ctx = Contexto(usuario_id=usuario.id, sede_id=sede.id)
    _, token = impresion.crear_agente(db, ctx, nombre)
    ini = configparser.ConfigParser(interpolation=None)
    ini["agente"] = {
        "url_api": url_api,
        "token": token,
        "impresora": impresora,
        "modo": "windows",
        "carpeta_archivo": str(ruta_ini.parent / "tickets"),
        "intervalo": "1.5",
    }
    ruta_ini.parent.mkdir(parents=True, exist_ok=True)
    with ruta_ini.open("w", encoding="utf-8") as f:
        ini.write(f)
    print(f"Impresora «{impresora}» conectada.")


def semilla_demo(email: str, lunes: date | None) -> None:
    """Carga una semana de ejemplo en la primera sede activa (solo si no tiene ventas)."""
    lunes = lunes or hoy() - timedelta(days=hoy().weekday() + 7)  # el lunes de la semana pasada
    with SesionLocal() as db:
        usuario = db.scalar(select(Usuario).where(Usuario.email == normalizar_email(email)))
        if usuario is None:
            sys.exit(f"No existe el usuario {email}; créalo con crear-admin.")
        sede = db.scalar(select(Sede).where(Sede.activa).order_by(Sede.creado_en))
        try:
            sembrar_demo(db, usuario.id, sede.id, lunes)
        except SedeConVentas as e:
            sys.exit(str(e))
        db.commit()
        print(f"Semana de ejemplo cargada en {sede.nombre} desde el lunes {lunes:%d/%m/%Y}.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="comando", required=True)
    admin = sub.add_parser("crear-admin", help="Crea el usuario administrador inicial")
    admin.add_argument("--email", required=True)
    admin.add_argument("--nombre", required=True)
    admin.add_argument("--clave", help="Solo para scripts; si se omite se pide sin mostrarla")
    admin.add_argument(
        "--clave-stdin", action="store_true", help="Lee la clave de una línea de la entrada"
    )
    imp = sub.add_parser("conectar-impresora", help="Conecta el programa de impresión del PC")
    imp.add_argument("--email", help="Administrador a cuyo nombre queda; por defecto, el primero")
    imp.add_argument("--impresora", required=True, help="Nombre exacto en Windows")
    imp.add_argument("--nombre", default="PC del local")
    imp.add_argument("--ini", required=True, type=Path, help="Ruta de agente.ini")
    imp.add_argument("--url-api", required=True)
    sub.add_parser("sincronizar-permisos", help="Sincroniza el catálogo de permisos y roles base")
    sub.add_parser("limpiar-idempotencia", help="Borra claves de idempotencia vencidas")
    sub.add_parser("verificar-inventario", help="Compara cada lote con sus movimientos (RN-09)")
    carta = sub.add_parser("cargar-carta", help="Carga la carta del menú si la sede no tiene")
    carta.add_argument("--email", required=True, help="Usuario administrador que la registra")
    demo = sub.add_parser("semilla-demo", help="Carga una semana de datos de ejemplo")
    demo.add_argument("--email", required=True, help="Usuario administrador que la registra")
    demo.add_argument(
        "--lunes", type=date.fromisoformat, help="aaaa-mm-dd; por defecto, el de la semana pasada"
    )
    args = parser.parse_args()

    if args.comando == "crear-admin":
        clave = leer_clave(sys.stdin) if args.clave_stdin else args.clave
        crear_admin(args.email, args.nombre, clave)
    elif args.comando == "conectar-impresora":
        with SesionLocal() as db:
            conectar_impresora(db, args.email, args.impresora, args.nombre, args.ini, args.url_api)
            db.commit()
    elif args.comando == "sincronizar-permisos":
        with SesionLocal() as db:
            permisos.sincronizar(db)
            db.commit()
        print("Permisos sincronizados.")
    elif args.comando == "limpiar-idempotencia":
        with SesionLocal() as db:
            n = limpiar_vencidas(db)
            db.commit()
        print(f"{n} claves vencidas eliminadas.")
    elif args.comando == "cargar-carta":
        with SesionLocal() as db:
            mensaje = cargar_carta(db, args.email)
            db.commit()
        print(mensaje)
    elif args.comando == "semilla-demo":
        semilla_demo(args.email, args.lunes)
    elif args.comando == "verificar-inventario":
        with SesionLocal() as db:
            verificaciones = verificar_inventario(db)
            db.commit()
        con_diferencias = [v for v in verificaciones if v.diferencias]
        for v in verificaciones:
            print(f"Sede {v.sede_id}: {v.lotes_revisados} lotes, {len(v.diferencias)} diferencias.")
        if con_diferencias:
            sys.exit(1)


if __name__ == "__main__":
    main()
