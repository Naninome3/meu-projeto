# Organizador Contábil Inteligente (CLI)

Aplicativo em Python para:

1. Tratar e organizar dados (detecção de colunas e reestruturação em `Conta | Período | Valor`).
2. Converter valores textuais em número real com suporte a formatos PT-BR e EN-US.
3. Padronizar contas e inferir grupos contábeis.
4. Calcular totais, validações e indicadores.
5. Gerar resultado final em JSON com tabelas, inconsistências e resumo.

## Uso

```bash
python app.py caminho/arquivo.csv -o resultado_contabil.json
```

## Testes

```bash
pytest
```
