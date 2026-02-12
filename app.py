from __future__ import annotations

import argparse
from pathlib import Path

from src.accounting_processor import process_file, save_result


def main() -> None:
    parser = argparse.ArgumentParser(description="App de tratamento e análise contábil (CSV)")
    parser.add_argument("input", help="Arquivo CSV de entrada")
    parser.add_argument("-o", "--output", default="resultado_contabil.json", help="Arquivo JSON de saída")
    args = parser.parse_args()

    result = process_file(args.input)
    save_result(result, args.output)

    print("Processamento concluído.")
    print(f"Arquivo de saída: {Path(args.output).resolve()}")
    print("Resumo:")
    print(result.summary)

    if result.inconsistencies:
        print("\nInconsistências:")
        for item in result.inconsistencies:
            print(f"- {item}")


if __name__ == "__main__":
    main()
