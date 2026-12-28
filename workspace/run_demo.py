import json
from pathlib import Path

from order_events import handler


def main() -> None:
    batch = json.loads((Path(__file__).parent / "examples" / "events_batch.json").read_text(encoding="utf-8"))
    print(json.dumps(handler(batch), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
