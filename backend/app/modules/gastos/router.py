import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere, requiere_alguno
from app.core.idempotencia import Idempotencia, idempotencia
from app.modules.gastos import compuestos, service
from app.modules.gastos.schemas import (
    AnulacionEntrada,
    CategoriaCrear,
    CategoriaEditar,
    CategoriaSalida,
    CompuestoCrear,
    CompuestoEditar,
    CompuestoSalida,
    CuotaPorPagar,
    CuotasEditar,
    Fuente,
    GastoCrear,
    GastoSalida,
    LigarGasto,
    PagoCuota,
)
from app.shared.listas import ParamsOrden
from app.shared.paginacion import Pagina, ParamsPagina, RangoFechas

router = APIRouter(tags=["Gastos"])

registrador = requiere_alguno("gastos.crear", "gastos.crear_caja")
lector = requiere_alguno("gastos.crear", "gastos.crear_caja", "reportes.ver")
editor_categorias = requiere("config.editar")


@router.get("/categorias-gasto", response_model=list[CategoriaSalida])
def listar_categorias(
    incluir_inactivas: bool = Query(False),
    ctx: Contexto = Depends(lector),
    db: Session = Depends(obtener_db),
):
    return service.listar_categorias(db, ctx, incluir_inactivas)


@router.post("/categorias-gasto", response_model=CategoriaSalida, status_code=201)
def crear_categoria(
    datos: CategoriaCrear,
    ctx: Contexto = Depends(editor_categorias),
    db: Session = Depends(obtener_db),
):
    c = service.crear_categoria(db, ctx, datos)
    db.commit()
    return c


@router.patch("/categorias-gasto/{categoria_id}", response_model=CategoriaSalida)
def editar_categoria(
    categoria_id: uuid.UUID,
    datos: CategoriaEditar,
    ctx: Contexto = Depends(editor_categorias),
    db: Session = Depends(obtener_db),
):
    c = service.editar_categoria(db, ctx, categoria_id, datos)
    db.commit()
    return c


@router.get("/gastos", response_model=Pagina[GastoSalida])
def listar_gastos(
    params: ParamsPagina = Depends(),
    rango: RangoFechas = Depends(),
    fuente: Fuente | None = Query(None),
    categoria_id: uuid.UUID | None = Query(None),
    estado: Literal["registrado", "anulado"] | None = Query(None),
    q: str | None = Query(None, max_length=100, description="Descripción o categoría"),
    orden: ParamsOrden = Depends(),
    ctx: Contexto = Depends(lector),
    db: Session = Depends(obtener_db),
):
    items, total = service.listar(
        db, ctx, params, rango, fuente, categoria_id, estado, q=q, orden=orden.orden
    )
    return Pagina(items=items, total=total, page=params.page, size=params.size)


@router.get("/gastos/{gasto_id}", response_model=GastoSalida)
def obtener_gasto(
    gasto_id: uuid.UUID,
    ctx: Contexto = Depends(lector),
    db: Session = Depends(obtener_db),
):
    return service.salida(db, service.obtener(db, ctx, gasto_id))


@router.post("/gastos", response_model=GastoSalida, status_code=201)
def crear_gasto(
    datos: GastoCrear,
    ctx: Contexto = Depends(registrador),
    idem: Idempotencia = Depends(idempotencia()),
    db: Session = Depends(obtener_db),
):
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    salida = service.salida(db, service.crear(db, ctx, datos)).model_dump(mode="json")
    idem.guardar(db, 201, salida)
    db.commit()
    return salida


@router.post("/gastos/{gasto_id}/anular", response_model=GastoSalida)
def anular_gasto(
    gasto_id: uuid.UUID,
    datos: AnulacionEntrada,
    ctx: Contexto = Depends(requiere("gastos.anular")),
    db: Session = Depends(obtener_db),
):
    g = service.anular(db, ctx, gasto_id, datos.motivo)
    db.commit()
    return service.salida(db, g)


# --- Gastos compuestos (#66) ------------------------------------------------------------------

lector_compuestos = requiere_alguno(
    "gastos.crear", "gastos.crear_caja", "gastos.anular", "reportes.ver"
)


@router.post("/gastos-compuestos", response_model=CompuestoSalida, status_code=201)
def crear_compuesto(
    datos: CompuestoCrear,
    ctx: Contexto = Depends(requiere("gastos.crear")),
    idem: Idempotencia = Depends(idempotencia(requerida=True)),
    db: Session = Depends(obtener_db),
):
    """Un gasto que se paga por partes: genera sus cuotas con la frecuencia escogida."""
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    salida = compuestos.salida(db, compuestos.crear(db, ctx, datos)).model_dump(mode="json")
    idem.guardar(db, 201, salida)
    db.commit()
    return salida


@router.get("/gastos-compuestos", response_model=list[CompuestoSalida])
def listar_compuestos(
    estado: Literal["vigente", "anulado"] = Query("vigente"),
    ctx: Contexto = Depends(lector_compuestos),
    db: Session = Depends(obtener_db),
):
    return compuestos.listar(db, ctx, estado)


@router.get("/gastos-compuestos/por-pagar", response_model=list[CuotaPorPagar])
def cuotas_por_pagar(
    ctx: Contexto = Depends(lector_compuestos),
    db: Session = Depends(obtener_db),
):
    """Cuotas vencidas y de los próximos 30 días. Antes crea los periodos que se repiten."""
    filas = compuestos.por_pagar(db, ctx)
    db.commit()
    return filas


@router.get("/gastos-compuestos/{compuesto_id}", response_model=CompuestoSalida)
def obtener_compuesto(
    compuesto_id: uuid.UUID,
    ctx: Contexto = Depends(lector_compuestos),
    db: Session = Depends(obtener_db),
):
    return compuestos.salida(db, compuestos.obtener(db, ctx, compuesto_id))


@router.patch("/gastos-compuestos/{compuesto_id}", response_model=CompuestoSalida)
def editar_compuesto(
    compuesto_id: uuid.UUID,
    datos: CompuestoEditar,
    ctx: Contexto = Depends(requiere("gastos.crear")),
    db: Session = Depends(obtener_db),
):
    c = compuestos.editar(db, ctx, compuesto_id, datos)
    salida = compuestos.salida(db, c)
    db.commit()
    return salida


@router.put("/gastos-compuestos/{compuesto_id}/cuotas", response_model=CompuestoSalida)
def editar_cuotas(
    compuesto_id: uuid.UUID,
    datos: CuotasEditar,
    ctx: Contexto = Depends(requiere("gastos.crear")),
    db: Session = Depends(obtener_db),
):
    c = compuestos.editar_cuotas(db, ctx, compuesto_id, datos)
    salida = compuestos.salida(db, c)
    db.commit()
    return salida


@router.post("/gastos-compuestos/{compuesto_id}/anular", response_model=CompuestoSalida)
def anular_compuesto(
    compuesto_id: uuid.UUID,
    datos: AnulacionEntrada,
    ctx: Contexto = Depends(requiere("gastos.anular")),
    db: Session = Depends(obtener_db),
):
    c = compuestos.anular(db, ctx, compuesto_id, datos.motivo)
    salida = compuestos.salida(db, c)
    db.commit()
    return salida


@router.post(
    "/gastos-compuestos/cuotas/{cuota_id}/pagar", response_model=GastoSalida, status_code=201
)
def pagar_cuota(
    cuota_id: uuid.UUID,
    datos: PagoCuota,
    ctx: Contexto = Depends(registrador),
    idem: Idempotencia = Depends(idempotencia(requerida=True)),
    db: Session = Depends(obtener_db),
):
    """El pago es un gasto normal (sale de su fuente) ligado a la cuota."""
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    salida = service.salida(db, compuestos.pagar_cuota(db, ctx, cuota_id, datos)).model_dump(
        mode="json"
    )
    idem.guardar(db, 201, salida)
    db.commit()
    return salida


@router.get("/gastos-compuestos/cuotas/{cuota_id}/ligables", response_model=list[GastoSalida])
def gastos_ligables(
    cuota_id: uuid.UUID,
    ctx: Contexto = Depends(requiere("gastos.crear")),
    db: Session = Depends(obtener_db),
):
    """Gastos ya registrados sueltos que pueden ser el pago de esta cuota."""
    return [service.salida(db, g) for g in compuestos.ligables(db, ctx, cuota_id)]


@router.post("/gastos-compuestos/cuotas/{cuota_id}/ligar", response_model=GastoSalida)
def ligar_gasto(
    cuota_id: uuid.UUID,
    datos: LigarGasto,
    ctx: Contexto = Depends(requiere("gastos.crear")),
    db: Session = Depends(obtener_db),
):
    g = compuestos.ligar_gasto(db, ctx, cuota_id, datos.gasto_id)
    salida = service.salida(db, g)
    db.commit()
    return salida
