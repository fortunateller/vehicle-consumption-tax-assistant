"""Resolve a sale using actual vehicle fields, reusable profiles and dealer defaults."""
from collections import defaultdict
from decimal import Decimal
import re

from .tax import model_key, normalized, standard_profile


def capacity_ml(raw, liters=False):
    """Accept whole mL or litres convertible to whole mL. Never parse a VIN, kW or trim number."""
    text = normalized(raw)
    match = re.fullmatch(r"(\d{1,5}(?:\.\d{1,3})?)(ML|CC|CM3|毫升|L|升)?", text)
    if not match:
        return None
    value, unit = Decimal(match[1]), match[2]
    if unit in ("L", "升") or (not unit and (liters or 0 < value < 20)):
        value *= 1000
    if value != value.to_integral_value() or not (value == 0 or 100 <= value <= 20000):
        return None
    return int(value)


def vehicle_kind(raw):
    name = normalized(raw)
    if name in ("乘用车", "小型普通客车", "小型轿车", "轿车", "小型越野客车", "SUV", "MPV", "PASSENGER"):
        return "passenger"
    if name in ("中轻型商用客车", "中轻型客车", "BUS"):
        return "bus"
    return ""


def power_type(raw):
    text = normalized(raw)
    if any(word in text for word in ("混合动力", "混动", "增程", "HEV", "汽油", "柴油", "天然气")):
        return "engine"
    if text in ("纯电", "纯电动", "纯电动汽车", "电", "EV", "BEV", "ELECTRIC"):
        return "electric"
    if text in ("燃料电池", "氢燃料电池", "FCEV"):
        return "fuelcell"
    if text in ("无排量", "无气缸容量"):
        return "none"
    return ""


def read_specs(data):
    fields = {}
    kind = vehicle_kind(data.get("kind"))
    if kind:
        fields["kind"] = kind
    power = power_type(data.get("power"))
    if power:
        fields["power"] = power
    for key in ("capacity", "liters"):
        if data.get(key) in (None, "", "—", "-", "/"):
            continue
        cc = capacity_ml(data[key], key == "liters")
        if cc is None or ("cc" in fields and fields["cc"] != cc):
            fields["conflict"] = "排量数据无效或不一致，请核对车辆资料"
        elif cc or power:
            fields["cc"] = cc
    if "cc" in fields and fields["cc"]:
        fields.setdefault("power", "engine")
    if power and power != "engine":
        fields.setdefault("cc", 0)
    return fields


def incompatible(specs):
    for field in ("kind", "cc"):
        if len({s[field] for s in specs if field in s}) > 1:
            return True
    types = {s["power"] for s in specs if s.get("power") and s["power"] != "none"}
    sizes = {s["cc"] for s in specs if "cc" in s}
    if len(types) > 1 or ("engine" in types and 0 in sizes):
        return True
    return any(s.get("power") in ("electric", "fuelcell", "none") for s in specs) and any(sizes)


def key_values(data):
    if data.get("model") and data.get("series"):
        yield ("pair", model_key(data["series"], data["model"]))
    for field in ("certificate_model", "ocn"):
        if data.get(field):
            yield (field, normalized(data[field]))


def merged(items):
    return {k: v for item in items for k, v in item.items() if k in ("kind", "power", "cc") and v is not None}


class VehicleCatalog:
    def __init__(self, profiles, factory_rows):
        self.profiles = profiles
        self.index = defaultdict(list)
        for saved in profiles.values():
            for key in key_values(saved):
                self.index[key].append((saved, "已保存车型"))
        # Keep evidence attached to the imported file. Withdrawing that file removes the hint.
        for row in factory_rows:
            spec = read_specs(row.data)
            if not spec or spec.get("conflict") or row.data.get("input_issue") or incompatible([spec]):
                continue
            for key in key_values(row.data):
                self.index[key].append((spec, row.label))

    def resolve(self, sale, factory):
        series, model = sale.get("series", ""), sale.get("model", "")
        defaults = standard_profile(series, model)
        other = standard_profile(factory.get("series"), factory.get("model"))
        result = {**other, **defaults, "series": series, "model": model}
        for key in ("certificate_model", "ocn"):
            if factory.get(key) or sale.get(key):
                result[key] = factory.get(key) or sale[key]
        saved = self.profiles.get(model_key(series, model))
        direct = [(read_specs(factory), "厂家资料"), (read_specs(sale), "销售明细")]
        if saved:
            direct.append((saved, "门店设置"))
        direct = [(s, label) for s, label in direct if s]
        specs = [s for s, _ in direct]
        sources = [label for _, label in direct]
        conflict = next((s["conflict"] for s in specs if s.get("conflict")), "")
        if incompatible(specs):
            conflict = "车型资料的类别、动力或排量不一致，请核对销售表、厂家资料和门店设置"
        resolved = merged(specs)
        # Exact row values take priority. Only use other vehicles for a unique, consistent match.
        hints = []
        if not saved and ("cc" not in resolved or "kind" not in resolved):
            for key in dict.fromkeys([*key_values(sale), *key_values(factory)]):
                if key[0] == "pair" and "cc" in resolved:
                    continue
                candidates = self.index.get(key, [])
                if not candidates:
                    continue
                if incompatible([s for s, _ in candidates]):
                    if "cc" not in resolved:
                        conflict = "同配置或整车型号存在不同的车型资料，请按合格证补充"
                    continue
                hints.extend(candidates)
            if incompatible([s for s, _ in hints] + specs):
                conflict = "销售车型与厂家整车型号或 OCN 对应的车型资料不一致"
            elif hints:
                for field, value in merged(s for s, _ in hints).items():
                    if field not in resolved:
                        resolved[field] = value
                        source = next(label for spec, label in hints if spec.get(field) == value)
                        sources.append("同配置匹配 " + source)
        if not saved and incompatible([defaults, other]):
            conflict = "车系与厂家动力类型不一致，请核对车型资料"
        if not saved and "cc" not in resolved:
            sizes = {p["nominal_cc"] for p in (defaults, other) if "nominal_cc" in p}
            if len(sizes) > 1:
                conflict = "销售表与厂家车系的排量标识不一致，请核对车型资料"
        if not saved and resolved.get("power") and defaults.get("power") and (
                (resolved["power"] == "engine") != (defaults["power"] == "engine")):
            conflict = "车系与车辆资料的动力类型不一致，请核对车型资料"
        if not saved and resolved.get("cc") and result.get("nominal_cc") and (
                abs(resolved["cc"] - result["nominal_cc"]) > 100):
            conflict = "车辆排量与车系标识相差超过 100 mL，请核对车型资料"
        if saved and any(saved.get(key) and result.get(key)
                         and normalized(saved[key]) != normalized(result[key]) for key in ("ocn", "certificate_model")):
            conflict = "已保存车型与车辆资料的整车型号或 OCN 不一致，请逐车核对"
        if "cc" in resolved or "power" in resolved and resolved["power"] != result.get("power"):
            for field in ("nominal_cc", "cc", "power", "basis"):
                result.pop(field, None)
        result.update(resolved)
        if saved and "cc" not in result and saved.get("nominal_cc"):
            result["nominal_cc"] = saved["nominal_cc"]
        if result.get("kind") == "outside":
            result.pop("nominal_cc", None)
        if result.get("nominal_cc"):
            sources.append("车系标识")
        elif not sources and result.get("basis"):
            sources.append(result["basis"])
        if conflict:
            result["conflict"] = conflict
        result["basis"] = "、".join(dict.fromkeys(sources))
        return result
