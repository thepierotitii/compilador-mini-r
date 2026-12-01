from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import json


@dataclass
class IRInstruction:
    """Representa una instrucción de código intermedio (Three-Address / Data-Pipeline IR)."""
    op: str
    result: Optional[str] = None
    args: List[Any] = field(default_factory=list)
    kwargs: Dict[str, Any] = field(default_factory=dict)

    def _format_val(self, val: Any) -> str:
        if isinstance(val, dict) or isinstance(val, list):
            return json.dumps(val, ensure_ascii=False)
        if isinstance(val, str):
            return val
        return repr(val)

    def __str__(self) -> str:
        parts = [self._format_val(a) for a in self.args]
        for k, v in self.kwargs.items():
            parts.append(f"{k}={self._format_val(v)}")
        args_str = ", ".join(parts)

        if self.result is not None:
            if args_str:
                return f"{self.result} = {self.op} {args_str}"
            return f"{self.result} = {self.op}"
        else:
            if args_str:
                return f"{self.op} {args_str}"
            return self.op


class IRProgram:
    """Contenedor del programa completo en Representación Intermedia (IR)."""

    def __init__(self):
        self.instructions: List[IRInstruction] = []
        self._temp_counter = 0

    def new_temp(self) -> str:
        name = f"t{self._temp_counter}"
        self._temp_counter += 1
        return name

    def emit(
        self,
        op: str,
        result: Optional[str] = None,
        args: Optional[List[Any]] = None,
        kwargs: Optional[Dict[str, Any]] = None,
    ) -> IRInstruction:
        instr = IRInstruction(
            op=op,
            result=result,
            args=args if args is not None else [],
            kwargs=kwargs if kwargs is not None else {},
        )
        self.instructions.append(instr)
        return instr

    def to_text(self) -> str:
        return "\n".join(str(instr) for instr in self.instructions)

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_text() + "\n")
