"""Load and render prompt templates from the prompts folder."""

from pathlib import Path
from string import Template
from typing import Dict, Union


class PromptManager:
    """Load ``*.txt``/``*.prompt`` templates and render them with context values."""

    def __init__(self, prompts_dir: Union[str, Path]):
        self.prompts_dir = Path(prompts_dir)
        self._cache: Dict[str, Template] = {}

    def available(self) -> Dict[str, str]:
        prompts: Dict[str, str] = {}
        if not self.prompts_dir.exists():
            return prompts
        for path in sorted([*self.prompts_dir.glob("*.txt"), *self.prompts_dir.glob("*.prompt")]):
            prompts[path.stem] = str(path)
        return prompts

    def _load(self, name: str) -> Template:
        if name in self._cache:
            return self._cache[name]
        for suffix in (".txt", ".prompt"):
            path = self.prompts_dir / f"{name}{suffix}"
            if path.exists():
                template = Template(path.read_text(encoding="utf-8"))
                self._cache[name] = template
                return template
        raise FileNotFoundError(f"Prompt template '{name}' not found in {self.prompts_dir}")

    def render(self, name: str, **context: object) -> str:
        try:
            template = self._load(name)
        except FileNotFoundError:
            return ""
        return template.safe_substitute(**context).strip()
