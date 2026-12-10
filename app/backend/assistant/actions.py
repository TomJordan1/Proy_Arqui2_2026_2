"""Lenguaje de acciones de TukiTuki AI. Cada argumento pertenece al simulador."""
from dataclasses import dataclass
from enum import StrEnum
import re
import unicodedata

from app.backend.contracts import AUTOMATIC_LIMIT, BlockId, DATA_BASE, DATA_SIZE, WORD_MASK
from app.backend.assistant.response_parser import ProtocolError, int_field, object_fields


class InteractionMode(StrEnum):
    CONSULT = "Consultivo"
    INTERACTIVE = "Interactivo"
    DEMO = "Demostración guiada"


ActionValue = str | int | bool


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    arguments: tuple[ActionValue, ...] = ()

    @property
    def impact(self) -> int:
        return _ACTIONS[self.name][0]

    @property
    def label(self) -> str:
        detail = ", ".join(str(value) for value in self.arguments)
        label = _ACTIONS[self.name][1]
        return f"{label} ({detail})" if detail else label


@dataclass(frozen=True, slots=True)
class ActionReply:
    message: str
    ok: bool = True
    running: bool = False


_BLOCKS = tuple(BlockId)
_PC = re.compile(r"(?:0x[0-9a-f]{1,8}|[0-9]{1,4}|[a-z_][\w.]{0,47}|selección)", re.I)
_WORD = r"-?(?:0x[0-9a-f]{1,8}|[0-9]{1,10})"
_COUNTS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
           "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10}
_DIRECTIONS = {"derecha": (1, 0), "izquierda": (-1, 0), "arriba": (0, -1), "abajo": (0, 1)}
_COMPONENTS = {"mux pc": BlockId.MUXPC, "pc": BlockId.PC, "imem": BlockId.IMEM,
               "memoria de instrucciones": BlockId.IMEM, "control": BlockId.CONTROL,
               "unidad de control": BlockId.CONTROL, "regfile": BlockId.REGFILE,
               "banco de registros": BlockId.REGFILE, "alu": BlockId.ALU, "dmem": BlockId.DMEM,
               "memoria de datos": BlockId.DMEM, "mux wb": BlockId.MUXWB, "este componente": "selección"}
_COMPONENT_PATTERN = "|".join(_COMPONENTS)
_PANELS = {"consola": "console", "chat": "tutor", "tukituki ai": "tutor", "ensamblador": "listing",
           "registros": "state", "estado": "state"}
_SPEEDS = {"lento": "Lento", "normal": "Normal", "rapido": "Rápido"}

# Impacto, texto de aprobación y dominios de los argumentos posicionales.
_ACTIONS = {
    "play": (2, "Iniciar la ejecución", ()),
    "pause": (2, "Pausar la ejecución", ()),
    "stop": (2, "Detener la ejecución", ()),
    "step": (2, "Avanzar una fase", ()),
    "reset": (2, "Reiniciar la simulación", ()),
    "run_n": (2, "Ejecutar instrucciones", ((1, AUTOMATIC_LIMIT),)),
    "run_to": (2, "Ejecutar hasta el PC", (_PC,)),
    "speed": (2, "Cambiar la velocidad", (tuple(_SPEEDS.values()),)),
    "input": (2, "Enviar entrada pendiente", (re.compile(r"[^\r\n]{0,1024}"),)),
    "focus": (1, "Enfocar el componente", (_BLOCKS,)),
    "block": (1, "Resaltar el componente", (_BLOCKS,)),
    "register": (1, "Resaltar el registro x", ((0, 31),)),
    "instruction": (1, "Resaltar la instrucción", (_PC,)),
    "route": (1, "Resaltar la ruta", (re.compile(r"bus-[a-z0-9-]{1,30}"),)),
    "zoom": (1, "Cambiar la ampliación (%)", ((100, 260),)),
    "zoom_delta": (1, "Ajustar la ampliación (%)", ((-60, 60),)),
    "pan": (1, "Desplazar la vista", ((-200, 200), (-200, 200))),
    "center": (1, "Centrar el diagrama", ()),
    "move": (3, "Mover el componente (dx, dy)", ((*_BLOCKS, "selección"), (-48, 48), (-48, 48))),
    "panel": (1, "Cambiar la visibilidad del panel", (tuple(sorted(set(_PANELS.values()))), bool)),
    "fullscreen": (1, "Cambiar pantalla completa", (bool,)),
    "guide": (1, "Cambiar la guía visual", (bool,)),
    "restore_layout": (3, "Restaurar la distribución del diagrama", ()),
    "example": (4, "Cargar un ejemplo integrado", ((1, 99),)),
    "temporary": (3, "Preparar un ejemplo temporal", ((1, 99),)),
    "assemble": (2, "Ensamblar el programa", ()),
    "write_register": (3, "Editar el registro x", ((1, 31), (-(1 << 31), WORD_MASK))),
    "write_memory": (3, "Editar la palabra en la dirección", ((DATA_BASE, DATA_BASE + DATA_SIZE - 4),
                                                              (-(1 << 31), WORD_MASK))),
    "undo": (3, "Deshacer la última edición", ()),
}
# Una propuesta remota requiere argumentos explícitos. La selección actual solo se usa con comandos locales.
REMOTE_ACTIONS = tuple(name for name in _ACTIONS if name not in ("input", "example", "temporary", "undo"))


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.casefold())
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())


def validate(action: Action) -> Action:
    spec = _ACTIONS.get(action.name)
    if spec is None or len(action.arguments) != len(spec[2]):
        raise ProtocolError("La acción o sus argumentos no están autorizados.")
    for value, domain in zip(action.arguments, spec[2], strict=True):
        if domain is bool:
            if type(value) is not bool:
                raise ProtocolError("Indica si quieres activar o desactivar el control.")
        elif isinstance(domain, re.Pattern):
            if not isinstance(value, str) or len(value) > 1024 or not domain.fullmatch(value):
                raise ProtocolError("El texto no coincide con el formato de la herramienta.")
        elif type(domain[0]) is int:
            int_field(value, *domain)
        elif not isinstance(value, str) or value not in domain:
            raise ProtocolError("El componente, panel o valor indicado no está disponible.")
    if action.name == "write_memory" and action.arguments[0] % 4:
        raise ProtocolError("La dirección de memoria debe ser múltiplo de 4.")
    return action


def remote_action(args: dict) -> Action:
    fields = object_fields(args, {"action", "arguments"})
    name, values = fields["action"], fields["arguments"]
    if (name not in REMOTE_ACTIONS or not isinstance(values, list) or len(values) > 3
            or "selección" in values):
        raise ProtocolError("La herramienta requiere un destino y argumentos permitidos.")
    return validate(Action(name, tuple(values)))


def _number(text: str) -> int:
    return int(text, 16 if "0x" in text else 10)


def _speed(match: re.Match) -> tuple:
    return (_SPEEDS[match[1]],)


def _direction(match: re.Match, step: int) -> tuple:
    scale = int(match[2]) if match[2] else step
    return tuple(axis * scale for axis in _DIRECTIONS[match[1]])


def _move(match: re.Match) -> tuple:
    scale = int(match[3]) if match[3] else 12
    return (_COMPONENTS[match[1]], *(axis * scale for axis in _DIRECTIONS[match[2]]))


_FIXED = {
    "dale play": "play", "play": "play", "ejecuta": "play", "inicia la simulacion": "play",
    "ejecuta el programa": "play", "reanuda la ejecucion": "play", "arranca el programa": "play",
    "pausa": "pause", "pausa el programa": "pause", "pausa la simulacion": "pause",
    "deten": "stop", "stop": "stop", "deten el programa": "stop", "deten la simulacion": "stop",
    "paso": "step", "step": "step", "avanza una fase": "step", "da un paso": "step",
    "reinicia": "reset", "reinicia la simulacion": "reset", "reinicia el programa": "reset",
    "ensambla": "assemble", "ensambla el programa": "assemble", "valida el programa": "assemble",
    "deshaz el cambio": "undo", "deshacer": "undo", "deshaz la ultima edicion": "undo",
    "centra el datapath": "center", "centra el diagrama": "center",
    "restaura la distribucion original": "restore_layout", "restaura el diagrama": "restore_layout",
}
_PATTERNS = (
    (r"(?:ejecuta|avanza) (\d{1,5}|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez) instruccion(?:es)?",
     "run_n", lambda m: (_COUNTS[m[1]] if m[1] in _COUNTS else int(m[1]),)),
    (r"ejecuta hasta (?:el pc |la etiqueta |la instruccion )?([a-z0-9_.]+|esta instruccion)",
     "run_to", lambda m: ("selección" if m[1] == "esta instruccion" else m[1],)),
    (r"(?:velocidad |velocidad a |cambia la velocidad a )(lento|normal|rapido)", "speed", _speed),
    (rf"(?:muestrame|enfoca|acerca) (?:la |el )?({_COMPONENT_PATTERN})", "focus", lambda m: (_COMPONENTS[m[1]],)),
    (rf"resalta (?:la |el )?({_COMPONENT_PATTERN})", "block", lambda m: (_COMPONENTS[m[1]],)),
    (r"resalta (?:el registro )?x(\d{1,2})", "register", lambda m: (int(m[1]),)),
    (r"resalta (?:la instruccion|el pc)(?: en)? ([a-z0-9_.]+)", "instruction", lambda m: (m[1],)),
    (r"resalta (?:la ruta |el bus )?(bus-[a-z0-9-]+)", "route", lambda m: (m[1],)),
    (r"(?:ajusta el )?zoom(?: al)? (\d{2,3}) ?%?", "zoom", lambda m: (int(m[1]),)),
    (r"(acerca|aleja) (?:el datapath|el diagrama|la vista)", "zoom_delta", lambda m: (20 if m[1] == "acerca" else -20,)),
    (r"desplaza (?:la vista|el diagrama) (?:a la |hacia )?(derecha|izquierda|arriba|abajo)(?: (\d{1,3}))?",
     "pan", lambda m: _direction(m, 48)),
    (rf"mueve (?:la |el )?({_COMPONENT_PATTERN}) (?:a la |hacia )?(derecha|izquierda|arriba|abajo)(?: (\d{{1,2}}))?",
     "move", _move),
    (r"(abre|muestra|cierra|oculta) (?:la |las |el |los )?(consola|chat|tukituki ai|ensamblador|registros|estado)",
     "panel", lambda m: (_PANELS[m[2]], m[1] in ("abre", "muestra"))),
    (r"(activa|abre|desactiva|sal de|entra en) (?:la )?pantalla completa",
     "fullscreen", lambda m: (m[1] in ("activa", "abre", "entra en"),)),
    (r"(activa|muestra|desactiva|oculta) (?:la )?guia(?: visual)?",
     "guide", lambda m: (m[1] in ("activa", "muestra"),)),
    (r"(?:carga|abre) (?:el )?ejemplo (\d{1,2})", "example", lambda m: (int(m[1]),)),
    (r"(?:crea|genera|prepara) (?:un |el )?ejemplo temporal (\d{1,2})", "temporary", lambda m: (int(m[1]),)),
    (rf"(?:cambia|asigna|escribe) (?:el valor de )?(?:el registro )?x(\d{{1,2}}) *(?:a |= *)({_WORD})",
     "write_register", lambda m: (int(m[1]), _number(m[2]))),
    (rf"(?:cambia|escribe) (?:la )?(?:memoria|palabra) (?:en )?({_WORD}) *(?:a |= *)({_WORD})",
     "write_memory", lambda m: (_number(m[1]), _number(m[2]))),
)


def local_action(prompt: str) -> Action | None:
    if prompt.startswith("¿") or prompt.endswith("?"):
        return None
    entered = re.fullmatch(r'(?:por favor,? )?(?:introduce|ingresa) (?:el dato )?("[^\r\n]*"|[^\s"]+)', prompt, re.I)
    if entered:
        text = entered[1]
        return Action("input", (text[1:-1] if len(text) > 1 and text.startswith('"') and text.endswith('"') else text,))
    text = re.sub(r"^(?:por favor,? )|(?:,? por favor)$", "", normalize(prompt).strip("¡!?. "))
    if text in _FIXED:
        return Action(_FIXED[text])
    for pattern, name, extract in _PATTERNS:
        match = re.fullmatch(pattern, text)
        if match:
            return Action(name, extract(match))
    return None


def action_intent(prompt: str) -> bool:
    text = normalize(prompt).strip("¿?¡! ")
    return not text.startswith(("no ", "nunca ", "que ", "por que ", "como ", "explica ")) and bool(re.search(
        r"\b(?:play|arranc\w*|ejecut\w*|reinici\w*|paus\w*|enfoc\w*|resalt\w*|mueve|desplaz\w*|activa|desactiva|abre|oculta)\b", text
    ))
