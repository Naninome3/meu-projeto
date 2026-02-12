from src.accounting_processor import parse_number, process_rows


def test_number_parser_formats():
    assert parse_number("1.234,56")[0] == 1234.56
    assert parse_number("1,234.56")[0] == 1234.56
    assert parse_number("(1.234,56)")[0] == -1234.56
    assert parse_number("R$ 1.234,56")[0] == 1234.56


def test_process_wide_period_columns():
    columns = ["Conta", "2023", "2024"]
    rows = [
        {"Conta": "Caixa e Bancos", "2023": "1.000,00", "2024": "1.500,00"},
        {"Conta": "Fornecedores", "2023": "(500,00)", "2024": "(700,00)"},
        {"Conta": "Capital Social", "2023": "500,00", "2024": "800,00"},
    ]

    result = process_rows(columns, rows)
    assert len(result.cleaned_data) == 6
    assert any(r["Conta"] == "Caixa" for r in result.cleaned_data)
    assert any(r["Tipo"] == "Total Contábil" for r in result.totals)
