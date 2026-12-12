from pydantic import BaseModel


class ResumenHoja(BaseModel):
    hoja: str
    crear: int = 0
    actualizar: int = 0
    igual: int = 0


class ErrorFila(BaseModel):
    hoja: str
    fila: int
    mensaje: str


class RevisionSalida(BaseModel):
    resumen: list[ResumenHoja]
    errores: list[ErrorFila]
