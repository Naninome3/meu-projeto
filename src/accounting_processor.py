from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


ACCOUNT_ALIASES = {
    "caixa": "Caixa",
    "caixa e bancos": "Caixa",
    "disponibilidades": "Caixa",
    "estoques": "Estoques",
    "clientes": "Clientes",
    "fornecedores": "Fornecedores",
    "emprestimos": "Empréstimos",
    "financiamentos": "Empréstimos",
    "capital social": "Capital Social",
    "lucros acumulados": "Lucros Acumulados",
}

GROUP_MAP = {
    "caixa": "Ativo Circulante",
    "clientes": "Ativo Circulante",
    "estoques": "Ativo Circulante",
    "investimentos": "Ativo Não Circulante",
    "imobilizado": "Ativo Não Circulante",
    "fornecedores": "Passivo Circulante",
    "salarios a pagar": "Passivo Circulante",
    "emprestimos": "Passivo Não Circulante",
    "financiamentos": "Passivo Não Circulante",
    "capital social": "Patrimônio Líquido",
    "lucros acumulados": "Patrimônio Líquido",
}

PERIOD_RE = re.compile(r"^(19|20)\d{2}([-/](0?[1-9]|1[0-2]))?$")


@dataclass
class ProcessingResult:
    cleaned_data: list[dict[str, Any]]
    totals: list[dict[str, Any]]
    inconsistencies: list[str]
    summary: str
    conversion_errors: list[dict[str, Any]]


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return text


def parse_number(raw_value: Any) -> tuple[float | None, str | None]:
    if raw_value is None:
        return None, "Valor vazio"
    text = str(raw_value).strip()
    if not text:
        return None, "Valor vazio"

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]

    text = text.replace("R$", "").replace("%", "").replace(" ", "")
    text = re.sub(r"[^\d,.-]", "", text)

    if text.startswith("-"):
        negative = True
        text = text[1:]

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        if text.count(",") == 1 and len(text.split(",")[-1]) <= 2:
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif text.count(".") > 1:
        text = text.replace(".", "")

    try:
        value = float(text)
    except ValueError:
        return None, f"Não foi possível converter '{raw_value}'"

    return (-value if negative else value), None


def is_period_like(value: Any) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    if PERIOD_RE.match(text):
        return True
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%Y"):
        try:
            datetime.strptime(text, fmt)
            return True
        except ValueError:
            continue
    return False


def read_csv(path: str) -> tuple[list[str], list[dict[str, str]]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(2048)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        reader = csv.DictReader(f, dialect=dialect)
        return reader.fieldnames or [], list(reader)


def remove_noise_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean = []
    seen = set()
    for row in rows:
        values = [str(v).strip() for v in row.values() if str(v).strip()]
        if not values:
            continue
        key = tuple(str(row.get(k, "")).strip() for k in sorted(row.keys()))
        if key in seen:
            continue
        seen.add(key)
        clean.append(row)
    return clean


def identify_columns(columns: list[str]) -> dict[str, Any]:
    norm_cols = {c: normalize_text(c) for c in columns}
    account_col = None
    group_col = None
    period_col = None
    value_cols: list[str] = []

    for c, n in norm_cols.items():
        if any(k in n for k in ["conta", "descricao"]):
            account_col = c
        elif "grupo" in n or "categoria" in n:
            group_col = c
        elif any(k in n for k in ["periodo", "ano", "mes", "data"]):
            period_col = c
        elif any(k in n for k in ["valor", "saldo", "montante"]):
            value_cols.append(c)

    if not account_col and columns:
        account_col = columns[0]

    for c in columns:
        if c in {account_col, group_col, period_col} or c in value_cols:
            continue
        if is_period_like(c):
            value_cols.append(c)

    if not value_cols:
        for c in columns:
            if c not in {account_col, group_col, period_col}:
                value_cols.append(c)
                break

    return {"account_col": account_col, "group_col": group_col, "period_col": period_col, "value_cols": value_cols}


def standardize_account(account: Any) -> str:
    text = str(account or "").strip()
    return ACCOUNT_ALIASES.get(normalize_text(text), text)


def infer_group(account: str, provided: Any) -> str | None:
    if provided and str(provided).strip():
        return str(provided).strip()
    return GROUP_MAP.get(normalize_text(account))


def reshape_rows(rows: list[dict[str, Any]], identified: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    account_col = identified["account_col"]
    group_col = identified["group_col"]
    period_col = identified["period_col"]
    value_cols = identified["value_cols"]

    clean_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for row in rows:
        for vcol in value_cols:
            period = row.get(period_col) if period_col else None
            if is_period_like(vcol):
                period = vcol
            value, err = parse_number(row.get(vcol))
            if err:
                errors.append({"Conta": row.get(account_col), "Período": period, "Valor Original": row.get(vcol), "Erro": err})
            account = standardize_account(row.get(account_col))
            group = infer_group(account, row.get(group_col) if group_col else None)
            clean_rows.append({"Conta": account, "Grupo": group, "Período": period, "Valor": value})

    return clean_rows, errors


def _sum_values(rows: list[dict[str, Any]]) -> float:
    return sum(r["Valor"] for r in rows if isinstance(r.get("Valor"), (int, float)))


def calculate_totals(clean_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    inconsistencies: list[str] = []
    totals: list[dict[str, Any]] = []

    account_totals: dict[str, float] = {}
    group_totals: dict[str, float] = {}

    for r in clean_rows:
        value = r.get("Valor")
        if not isinstance(value, (int, float)):
            continue
        account_totals[r["Conta"]] = account_totals.get(r["Conta"], 0.0) + value
        grp = r.get("Grupo") or "Sem Grupo"
        group_totals[grp] = group_totals.get(grp, 0.0) + value

    for k, v in account_totals.items():
        totals.append({"Conta": k, "Valor": v, "Tipo": "Total por Conta"})
    for k, v in group_totals.items():
        totals.append({"Conta": k, "Valor": v, "Tipo": "Total por Grupo"})

    ativo_total = group_totals.get("Ativo Circulante", 0.0) + group_totals.get("Ativo Não Circulante", 0.0)
    passivo_total = group_totals.get("Passivo Circulante", 0.0) + group_totals.get("Passivo Não Circulante", 0.0)
    pl_total = group_totals.get("Patrimônio Líquido", 0.0)

    totals.extend([
        {"Conta": "Ativo Total", "Valor": ativo_total, "Tipo": "Total Contábil"},
        {"Conta": "Passivo Total", "Valor": passivo_total, "Tipo": "Total Contábil"},
        {"Conta": "Patrimônio Líquido", "Valor": pl_total, "Tipo": "Total Contábil"},
    ])

    diff = ativo_total - (passivo_total + pl_total)
    if abs(diff) > 1e-6:
        inconsistencies.append(f"Balanço inconsistente: diferença de {diff:.2f} entre Ativo e Passivo+PL.")

    ac = group_totals.get("Ativo Circulante")
    pc = group_totals.get("Passivo Circulante")
    if ac is None or pc is None or pc == 0:
        inconsistencies.append("Não foi possível calcular Liquidez Corrente por falta de dados suficientes.")
    else:
        totals.append({"Conta": "Liquidez Corrente", "Valor": ac / pc, "Tipo": "Indicador"})
        totals.append({"Conta": "Capital de Giro", "Valor": ac - pc, "Tipo": "Indicador"})

    if ativo_total == 0:
        inconsistencies.append("Não foi possível calcular Endividamento e PL sobre Ativo (Ativo Total igual a zero).")
    else:
        totals.append({"Conta": "Endividamento", "Valor": passivo_total / ativo_total, "Tipo": "Indicador"})
        totals.append({"Conta": "PL sobre Ativo", "Valor": pl_total / ativo_total, "Tipo": "Indicador"})

    return totals, inconsistencies


def summarize(clean_rows: list[dict[str, Any]], inconsistencies: list[str], conversion_errors: list[dict[str, Any]]) -> str:
    contas = {r.get("Conta") for r in clean_rows}
    lines = [
        f"Registros limpos: {len(clean_rows)}",
        f"Contas distintas: {len(contas)}",
        f"Inconsistências: {len(inconsistencies)}",
        f"Erros de conversão: {len(conversion_errors)}",
    ]
    return "\n".join(lines)


def process_rows(columns: list[str], rows: list[dict[str, Any]]) -> ProcessingResult:
    no_noise = remove_noise_rows(rows)
    identified = identify_columns(columns)
    cleaned, errors = reshape_rows(no_noise, identified)
    totals, inconsistencies = calculate_totals(cleaned)
    summary = summarize(cleaned, inconsistencies, errors)
    return ProcessingResult(cleaned, totals, inconsistencies, summary, errors)


def process_file(path: str) -> ProcessingResult:
    ext = Path(path).suffix.lower()
    if ext != ".csv":
        raise ValueError("No ambiente atual, apenas arquivos CSV são suportados sem dependências externas.")
    cols, rows = read_csv(path)
    return process_rows(cols, rows)


def save_result(result: ProcessingResult, out_path: str) -> None:
    payload = {
        "cleaned_data": result.cleaned_data,
        "totals": result.totals,
        "inconsistencies": result.inconsistencies,
        "conversion_errors": result.conversion_errors,
        "summary": result.summary,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
