"""Export a portable Power BI project with embedded reporting aggregates."""

import json
from base64 import b64encode

import pandas as pd

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
PAGES = {
    "overview": "Portfolio overview",
    "segments": "Loan segments",
    "trends": "Origination trends",
    "exposure": "Risk exposure · Test",
    "validation": "Model validation · Test",
}
PORTFOLIO_FIELDS = {
    "origination_month": ("Origination month", "string"),
    "purpose": ("Loan purpose", "string"),
    "risk_band": ("Risk band", "string"),
    "loans": ("Loan count", "int64"),
    "defaults": ("Default count", "int64"),
    "principal": ("Principal amount", "double"),
    "defaulted_principal": ("Defaulted principal amount", "double"),
}
MEASURES = {
    "Loans": ("SUM('Portfolio'[Loan count])", "#,0"),
    "Defaults": ("SUM('Portfolio'[Default count])", "#,0"),
    "Default rate": ("DIVIDE([Defaults], [Loans])", "0.0%"),
    "Funded principal": ("SUM('Portfolio'[Principal amount])", "#,0"),
    "Defaulted principal": ("SUM('Portfolio'[Defaulted principal amount])", "#,0"),
    "Scored principal": (
        "CALCULATE([Funded principal], KEEPFILTERS('Portfolio'[Risk band] <> \"Unscored\"))",
        "#,0",
    ),
    "Scored default rate": (
        "CALCULATE([Default rate], KEEPFILTERS('Portfolio'[Risk band] <> \"Unscored\"))",
        "0.0%",
    ),
    "Scored loans": ("CALCULATE([Loans], KEEPFILTERS('Portfolio'[Risk band] <> \"Unscored\"))", "#,0"),
}
METRIC_LABELS = {
    "accuracy": "Accuracy",
    "roc_auc": "ROC AUC",
    "precision": "Precision",
    "recall": "Recall",
    "f1": "F1 score",
    "average_precision": "Average precision",
}


def write_json(path, data, schema=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if schema:
        data = {"$schema": SCHEMA + schema + "/schema.json", **data}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def model_table(name, frame, types, measures=None):
    # Embed the SQL summaries so the report travels with the project.
    rows = frame.to_json(orient="values", force_ascii=False, double_precision=15)
    encoded = b64encode(rows.encode("utf-8")).decode("ascii")
    chunks = [encoded[start : start + 3000] for start in range(0, len(encoded), 3000)]
    m_types = {"string": "type text", "int64": "Int64.Type", "double": "type number"}
    type_spec = ", ".join(f'{{"{column}", {m_types[data_type]}}}' for column, data_type in types.items())
    expression = [
        "let",
        "    Payload = Text.Combine({",
        *[
            "        " + json.dumps(chunk) + ("," if i + 1 < len(chunks) else "")
            for i, chunk in enumerate(chunks)
        ],
        "    }),",
        "    Rows = Json.Document(Binary.FromText(Payload, BinaryEncoding.Base64)),",
        "    Data = Table.FromRows(Rows, {" + ", ".join(json.dumps(column) for column in types) + "}),",
        "    Typed = Table.TransformColumnTypes(Data, {" + type_spec + '}, "en-US")',
        "in",
        "    Typed",
    ]
    result = {
        "name": name,
        "columns": [
            {
                "name": column,
                "dataType": data_type,
                "sourceColumn": column,
                "summarizeBy": "none",
                **(
                    {"formatString": "0.0%"}
                    if column in METRIC_LABELS.values()
                    or column in {"Threshold", "Majority baseline", "Test default rate"}
                    else {}
                ),
            }
            for column, data_type in types.items()
        ],
        "partitions": [
            {"name": name, "mode": "import", "source": {"type": "m", "expression": expression}}
        ],
    }
    if measures:
        result["measures"] = [
            {"name": measure, "expression": dax, "formatString": fmt}
            for measure, (dax, fmt) in measures.items()
        ]
    return result


def projection(spec):
    table, name, kind = spec
    return {
        "field": {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
        "queryRef": f"{table}.{name}",
        "nativeQueryRef": name,
        "active": True,
    }


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def visual(definition, page, order, kind, title, position, roles, sort=None):
    key = f"{page}_{order:02d}"
    x, y, width, height = position
    query = {
        "queryState": {
            role: {"projections": [projection(spec) for spec in fields]} for role, fields in roles.items()
        }
    }
    if sort:
        query["sortDefinition"] = {
            "sort": [{"field": projection(sort)["field"], "direction": "Ascending"}],
            "isDefaultSort": False,
        }
    data = {
        "name": key,
        "position": {
            "x": x,
            "y": y,
            "width": width,
            "height": height,
            "z": order * 1000,
            "tabOrder": order * 1000,
        },
        "visual": {
            "visualType": kind,
            "query": query,
            "visualContainerObjects": {
                "title": [{"properties": {"show": literal("true"), "text": literal("'" + title + "'")}}]
            },
            "drillFilterOtherVisuals": True,
        },
    }
    write_json(
        definition / "pages" / page / "visuals" / key / "visual.json",
        data,
        "item/report/definition/visualContainer/2.7.0",
    )


def overview_heading(definition, data_source):
    def paragraph(text, size, color):
        style = {"fontSize": size, "color": color, "fontFamily": "Segoe UI"}
        return {"textRuns": [{"value": text, "textStyle": style}]}

    paragraphs = [
        paragraph("RiskVision AI", "24pt", "#142638"),
        paragraph(f"Prem Sharma   /   {data_source}", "13pt", "#176759"),
    ]
    heading = {
        "name": "overview_heading",
        "position": {"x": 618, "y": 25, "width": 630, "height": 112, "z": 0, "tabOrder": 0},
        "visual": {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
        },
    }
    write_json(
        definition / "pages" / "overview" / "visuals" / "overview_heading" / "visual.json",
        heading,
        "item/report/definition/visualContainer/2.7.0",
    )


def export_report(path, model_name, data_source):
    definition = path / "definition"
    write_json(
        path / "definition.pbir",
        {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{model_name}"}}},
        "item/report/definitionProperties/2.0.0",
    )
    write_json(
        definition / "version.json", {"version": "2.0.0"}, "item/report/definition/versionMetadata/1.0.0"
    )
    base_theme = "CY24SU10"
    theme = {
        "themeCollection": {
            "baseTheme": {
                "name": base_theme,
                "type": "SharedResources",
                "reportVersionAtImport": {"visual": "2.1.0", "report": "3.0.0", "page": "2.0.0"},
            }
        },
        "resourcePackages": [
            {
                "name": "SharedResources",
                "type": "SharedResources",
                "items": [
                    {"name": base_theme, "path": f"BaseThemes/{base_theme}.json", "type": "BaseTheme"},
                ],
            }
        ],
    }
    write_json(definition / "report.json", theme, "item/report/definition/report/3.0.0")
    write_json(
        definition / "pages" / "pages.json",
        {"pageOrder": list(PAGES), "activePageName": "overview"},
        "item/report/definition/pagesMetadata/1.0.0",
    )
    for key, title in PAGES.items():
        page_title = f"{title} · {data_source}" if key == "overview" else title
        write_json(
            definition / "pages" / key / "page.json",
            {
                "name": key,
                "displayName": page_title,
                "displayOption": "FitToPage",
                "width": 1280,
                "height": 720,
            },
            "item/report/definition/page/2.1.0",
        )

    overview_heading(definition, data_source)

    def col(name, table="Portfolio"):
        return (table, name, "Column")

    def measure(name):
        return ("Portfolio", name, "Measure")

    month, purpose, band = (col(name) for name in ["Origination month", "Loan purpose", "Risk band"])
    for page in ["overview", "segments", "trends"]:
        visual(definition, page, 1, "slicer", "Loan purpose", (24, 20, 272, 128), {"Values": [purpose]})
        visual(
            definition, page, 2, "slicer", "Origination month", (310, 20, 272, 128), {"Values": [month]}
        )
    for i, name in enumerate(["Loans", "Default rate", "Funded principal", "Defaulted principal"]):
        visual(
            definition,
            "overview",
            i + 3,
            "card",
            name,
            (24 + i * 312, 166, 294, 104),
            {"Values": [measure(name)]},
        )
    visual(
        definition,
        "overview",
        7,
        "lineChart",
        "Monthly default rate",
        (24, 290, 738, 400),
        {"Category": [month], "Y": [measure("Default rate")]},
        month,
    )
    visual(
        definition,
        "overview",
        8,
        "donutChart",
        "Volume by purpose",
        (780, 290, 476, 400),
        {"Category": [purpose], "Y": [measure("Loans")]},
    )

    visual(
        definition,
        "segments",
        3,
        "clusteredBarChart",
        "Default rate by purpose",
        (24, 170, 600, 445),
        {"Category": [purpose], "Y": [measure("Default rate")]},
    )
    visual(
        definition,
        "segments",
        4,
        "tableEx",
        "Segment totals",
        (645, 170, 610, 445),
        {
            "Values": [
                purpose,
                *(measure(name) for name in ["Loans", "Defaults", "Default rate", "Funded principal"]),
            ]
        },
    )
    visual(
        definition,
        "trends",
        3,
        "lineChart",
        "Default rate by origination month",
        (24, 168, 1232, 250),
        {"Category": [month], "Y": [measure("Default rate")]},
        month,
    )
    visual(
        definition,
        "trends",
        4,
        "clusteredColumnChart",
        "Volume by origination month",
        (24, 436, 1232, 250),
        {"Category": [month], "Y": [measure("Loans")]},
        month,
    )

    visual(definition, "exposure", 1, "slicer", "Loan purpose", (24, 20, 270, 128), {"Values": [purpose]})
    visual(
        definition,
        "exposure",
        2,
        "card",
        "Held-out scored loans",
        (312, 20, 280, 128),
        {"Values": [measure("Scored loans")]},
    )
    visual(
        definition,
        "exposure",
        3,
        "clusteredBarChart",
        "Funded principal by held-out risk band",
        (24, 173, 610, 460),
        {"Category": [band], "Y": [measure("Scored principal")]},
    )
    visual(
        definition,
        "exposure",
        4,
        "clusteredBarChart",
        "Observed default rate by held-out risk band",
        (650, 173, 605, 460),
        {"Category": [band], "Y": [measure("Scored default rate")]},
    )

    model = col("Model", "Validation")
    names = list(METRIC_LABELS.values())
    visual(
        definition,
        "validation",
        1,
        "tableEx",
        "Held-out model metrics",
        (24, 24, 1232, 180),
        {
            "Values": [
                model,
                col("Selection", "Validation"),
                *(col(name, "Validation") for name in names),
                col("Threshold", "Validation"),
                col("Majority baseline", "Validation"),
                col("Test default rate", "Validation"),
            ]
        },
    )
    visual(
        definition,
        "validation",
        2,
        "tableEx",
        "Selected model confusion matrix",
        (24, 225, 550, 420),
        {"Values": [col(name, "Confusion") for name in ["Actual", "Predicted", "Count"]]},
    )
    visual(
        definition,
        "validation",
        3,
        "clusteredBarChart",
        "Precision and recall comparison",
        (592, 225, 664, 420),
        {
            "Category": [model],
            "Y": [("Validation", "Mean precision", "Measure"), ("Validation", "Mean recall", "Measure")],
        },
    )


def export_powerbi(directory, segments, report):
    model_name, report_name = "RiskVision.SemanticModel", "RiskVision.Report"
    portfolio = segments.rename(columns={key: value[0] for key, value in PORTFOLIO_FIELDS.items()})
    portfolio_types = dict(PORTFOLIO_FIELDS.values())
    validation = pd.DataFrame(
        [
            {
                "Model": model,
                "Selection": "Selected" if model == report["selected_model"] else "Candidate",
                **{label: result["test"][key] for key, label in METRIC_LABELS.items()},
                "Threshold": result["threshold"],
                "Majority baseline": report["majority_accuracy"],
                "Test default rate": report["test_default_rate"],
            }
            for model, result in report["results"].items()
        ]
    )
    validation_types = {
        name: "string" if name in {"Model", "Selection"} else "double" for name in validation
    }
    confusion = pd.DataFrame(
        [
            {
                "Actual": f"{i} · {actual}",
                "Predicted": f"{j} · {predicted}",
                "Count": report["confusion_matrix"][i][j],
            }
            for i, actual in enumerate(["No default", "Default"])
            for j, predicted in enumerate(["No default", "Default"])
        ]
    )
    validation_measures = {
        "Mean precision": ("AVERAGE('Validation'[Precision])", "0.0%"),
        "Mean recall": ("AVERAGE('Validation'[Recall])", "0.0%"),
    }
    write_json(
        directory / "RiskVision.pbip",
        {"version": "1.0", "artifacts": [{"report": {"path": report_name}}]},
        "pbip/pbipProperties/1.0.0",
    )
    write_json(
        directory / model_name / "definition.pbism",
        {"version": "4.2", "settings": {}},
        "item/semanticModel/definitionProperties/1.0.0",
    )
    tables = [
        model_table("Portfolio", portfolio[list(portfolio_types)], portfolio_types, MEASURES),
        model_table("Validation", validation, validation_types, validation_measures),
        model_table(
            "Confusion", confusion, {"Actual": "string", "Predicted": "string", "Count": "int64"}
        ),
    ]
    write_json(
        directory / model_name / "model.bim",
        {
            "name": "RiskVision",
            "compatibilityLevel": 1601,
            "model": {
                "culture": "en-US",
                "defaultPowerBIDataSourceVersion": "powerBI_V3",
                "tables": tables,
            },
        },
    )
    export_report(directory / report_name, model_name, report["data_source"])
