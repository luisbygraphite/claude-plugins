#!/usr/bin/env python3
"""openapi_diff.py — OpenAPI 3.x breaking-change guard (zero dependencies).

Compares two OpenAPI 3.x JSON documents (base -> head), resolves local $refs
with cycle protection, and classifies changes as breaking or non-breaking.

Usage:
    python3 openapi_diff.py base.json head.json [--format text|json|markdown] [--ci]

Exit codes:
    0  no breaking changes (or --ci not given)
    1  --ci given and at least one breaking change was found
    2  usage / file / JSON / OpenAPI format error
"""

import argparse
import json
import sys
from pathlib import Path

VERSION = "1.0.0"

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
MAX_SCHEMA_DEPTH = 40
MAX_REF_DEPTH = 20


class OpenApiError(Exception):
    """Fatal input error (exit code 2)."""


class RefError(Exception):
    """A $ref could not be resolved."""


class Document:
    """One OpenAPI document with local JSON Pointer resolution."""

    def __init__(self, data, label):
        self.data = data
        self.label = label

    def resolve_pointer(self, ref):
        if not isinstance(ref, str) or not ref.startswith("#/"):
            raise RefError("only local JSON Pointer $refs are supported: %r" % (ref,))
        node = self.data
        for raw in ref[2:].split("/"):
            token = raw.replace("~1", "/").replace("~0", "~")
            if isinstance(node, dict) and token in node:
                node = node[token]
            elif isinstance(node, list):
                try:
                    node = node[int(token)]
                except (ValueError, IndexError):
                    raise RefError("cannot resolve $ref %r" % ref)
            else:
                raise RefError("cannot resolve $ref %r" % ref)
        return node

    def deref(self, node):
        """Follow a chain of local $refs. Returns (resolved_node, refs_followed)."""
        if not isinstance(node, dict) or not isinstance(node.get("$ref"), str):
            return node, []
        seen = []
        cur = node
        depth = 0
        while isinstance(cur, dict) and isinstance(cur.get("$ref"), str):
            ref = cur["$ref"]
            if ref in seen:
                raise RefError("circular $ref chain: %s" % " -> ".join(seen + [ref]))
            seen.append(ref)
            cur = self.resolve_pointer(ref)
            depth += 1
            if depth > MAX_REF_DEPTH:
                raise RefError("$ref chain too deep: %s" % ref)
        return cur, seen


def _type_set(schema):
    if not isinstance(schema, dict):
        return None
    t = schema.get("type")
    if isinstance(t, str) and t:
        types = {t}
    elif isinstance(t, list):
        types = {x for x in t if isinstance(x, str) and x}
    else:
        return None
    if schema.get("nullable") is True:
        types.add("null")
    return types or None


def _fmt_types(types):
    if types is None:
        return "any"
    ordered = sorted(types, key=lambda x: (x == "null", x))
    return "|".join(ordered)


def _json_key(value):
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        return repr(value)


class DiffEngine:
    def __init__(self, base, head):
        self.base = base
        self.head = head
        self.findings = []
        self._seen = set()

    # ------------------------------------------------------------------ output

    def add(self, breaking, code, message, method=None, path=None, location=None):
        key = (bool(breaking), code, method, path, location, message)
        if key in self._seen:
            return
        self._seen.add(key)
        finding = {"breaking": bool(breaking), "code": code, "message": message}
        if method:
            finding["method"] = method.upper()
        if path:
            finding["path"] = path
        if location:
            finding["location"] = location
        self.findings.append(finding)

    def _ref_warning(self, exc, method, path, location):
        self.add(
            False,
            "ref.unresolved",
            "Could not resolve $ref (%s)" % exc,
            method=method,
            path=path,
            location=location,
        )

    def _deref_or_warn(self, doc, node, method, path, location):
        if not isinstance(node, dict):
            return node
        try:
            resolved, _ = doc.deref(node)
        except RefError as exc:
            self._ref_warning(exc, method, path, location)
            return None
        return resolved

    # -------------------------------------------------------------------- run

    def run(self):
        bp = self.base.data.get("paths")
        hp = self.head.data.get("paths")
        if not isinstance(bp, dict) or not isinstance(hp, dict):
            raise OpenApiError("'paths' must be an object in both documents")

        for path in bp:
            b_item = bp[path]
            if not isinstance(b_item, dict):
                continue
            if path not in hp:
                methods = sorted(m.upper() for m in b_item if m.lower() in HTTP_METHODS)
                suffix = " (%s)" % ", ".join(methods) if methods else ""
                self.add(True, "path.removed", "Endpoint removed%s" % suffix, path=path)
                continue
            h_item = hp[path]
            if not isinstance(h_item, dict):
                self.add(True, "path.changed", "Path item is no longer an object", path=path)
                continue

            for method in HTTP_METHODS:
                if method not in b_item:
                    continue
                if method not in h_item:
                    self.add(
                        True,
                        "method.removed",
                        "Method %s removed" % method.upper(),
                        method=method,
                        path=path,
                    )
                    continue
                if not isinstance(b_item[method], dict) or not isinstance(h_item[method], dict):
                    continue
                self._diff_operation(path, method, b_item, h_item)
            for method in HTTP_METHODS:
                if method in h_item and method not in b_item:
                    self.add(
                        False,
                        "method.added",
                        "New method %s added" % method.upper(),
                        method=method,
                        path=path,
                    )

        for path in hp:
            if path in bp:
                continue
            h_item = hp[path]
            methods = (
                sorted(m.upper() for m in h_item if m.lower() in HTTP_METHODS)
                if isinstance(h_item, dict)
                else []
            )
            suffix = " (%s)" % ", ".join(methods) if methods else ""
            self.add(False, "path.added", "New endpoint%s" % suffix, path=path)

        return self.findings

    # ------------------------------------------------------------- operation

    def _collect_params(self, doc, source, method, path):
        """Return {(in, name): resolved_parameter} from a parameters array."""
        out = {}
        if not isinstance(source, dict):
            return out
        params = source.get("parameters")
        if not isinstance(params, list):
            return out
        for raw in params:
            location = "parameters"
            if isinstance(raw, dict) and isinstance(raw.get("$ref"), str):
                location = "parameters[$ref=%s]" % raw["$ref"]
            resolved = self._deref_or_warn(doc, raw, method, path, location)
            if not isinstance(resolved, dict):
                continue
            name = resolved.get("name")
            where = resolved.get("in")
            if not isinstance(name, str) or not isinstance(where, str):
                continue
            out[(where, name)] = resolved
        return out

    @staticmethod
    def _param_schema(param):
        schema = param.get("schema")
        if isinstance(schema, dict):
            return schema
        content = param.get("content")
        if isinstance(content, dict):
            for media in content.values():
                if isinstance(media, dict) and isinstance(media.get("schema"), dict):
                    return media["schema"]
        return None

    def _diff_operation(self, path, method, b_item, h_item):
        b_op = b_item[method]
        h_op = h_item[method]

        b_params = self._collect_params(self.base, b_item, method, path)
        b_params.update(self._collect_params(self.base, b_op, method, path))
        h_params = self._collect_params(self.head, h_item, method, path)
        h_params.update(self._collect_params(self.head, h_op, method, path))

        for key, b_param in b_params.items():
            where, name = key
            location = "parameters.%s.%s" % (where, name)
            if key not in h_params:
                self.add(
                    True,
                    "param.removed",
                    "Parameter '%s' (in %s) removed" % (name, where),
                    method=method,
                    path=path,
                    location=location,
                )
                continue
            h_param = h_params[key]
            if not b_param.get("required") and h_param.get("required"):
                self.add(
                    True,
                    "param.became_required",
                    "Parameter '%s' (in %s) changed from optional to required" % (name, where),
                    method=method,
                    path=path,
                    location=location,
                )
            self._diff_schema(
                self._param_schema(b_param),
                self._param_schema(h_param),
                "request",
                method,
                path,
                location + ".schema",
                "parameter '%s'" % name,
            )

        for key, h_param in h_params.items():
            if key in b_params:
                continue
            where, name = key
            location = "parameters.%s.%s" % (where, name)
            if h_param.get("required"):
                self.add(
                    True,
                    "param.added_required",
                    "New required parameter '%s' (in %s) added" % (name, where),
                    method=method,
                    path=path,
                    location=location,
                )
            else:
                self.add(
                    False,
                    "param.added_optional",
                    "New optional parameter '%s' (in %s) added" % (name, where),
                    method=method,
                    path=path,
                    location=location,
                )

        self._diff_request_body(b_op, h_op, path, method)
        self._diff_responses(b_op, h_op, path, method)

    def _diff_request_body(self, b_op, h_op, path, method):
        b_raw = b_op.get("requestBody")
        h_raw = h_op.get("requestBody")
        b_rb = self._deref_or_warn(self.base, b_raw, method, path, "requestBody") if b_raw is not None else None
        h_rb = self._deref_or_warn(self.head, h_raw, method, path, "requestBody") if h_raw is not None else None
        if not isinstance(b_rb, dict):
            b_rb = None
        if not isinstance(h_rb, dict):
            h_rb = None

        if b_rb is not None and h_rb is None:
            self.add(
                True,
                "request_body.removed",
                "Request body removed",
                method=method,
                path=path,
                location="requestBody",
            )
            return
        if h_rb is not None and b_rb is None:
            if h_rb.get("required"):
                self.add(
                    True,
                    "request_body.added_required",
                    "New required request body added",
                    method=method,
                    path=path,
                    location="requestBody",
                )
            else:
                self.add(
                    False,
                    "request_body.added_optional",
                    "New optional request body added",
                    method=method,
                    path=path,
                    location="requestBody",
                )
            return
        if b_rb is None or h_rb is None:
            return

        if not b_rb.get("required") and h_rb.get("required"):
            self.add(
                True,
                "request_body.became_required",
                "Request body changed from optional to required",
                method=method,
                path=path,
                location="requestBody.required",
            )
        self._diff_content(
            b_rb.get("content"),
            h_rb.get("content"),
            "request",
            "request_body",
            method,
            path,
            "requestBody",
            "request body",
        )

    def _diff_content(self, b_content, h_content, direction, kind, method, path, location, label):
        b_c = b_content if isinstance(b_content, dict) else {}
        h_c = h_content if isinstance(h_content, dict) else {}
        for media in b_c:
            b_media = b_c[media]
            media_location = "%s.content.%s" % (location, media)
            if media not in h_c:
                self.add(
                    True,
                    "%s.media_type_removed" % kind,
                    "Media type '%s' removed" % media,
                    method=method,
                    path=path,
                    location=media_location,
                )
                continue
            h_media = h_c[media]
            b_schema = b_media.get("schema") if isinstance(b_media, dict) else None
            h_schema = h_media.get("schema") if isinstance(h_media, dict) else None
            self._diff_schema(
                b_schema,
                h_schema,
                direction,
                method,
                path,
                media_location + ".schema",
                "%s [%s]" % (label, media),
            )
        for media in h_c:
            if media not in b_c:
                self.add(
                    False,
                    "%s.media_type_added" % kind,
                    "Media type '%s' added" % media,
                    method=method,
                    path=path,
                    location="%s.content.%s" % (location, media),
                )

    def _diff_responses(self, b_op, h_op, path, method):
        b_resp = b_op.get("responses")
        h_resp = h_op.get("responses")
        b_resp = b_resp if isinstance(b_resp, dict) else {}
        h_resp = h_resp if isinstance(h_resp, dict) else {}

        for status, b_raw in b_resp.items():
            if str(status).startswith("x-"):
                continue
            location = "responses.%s" % status
            if status not in h_resp:
                self.add(
                    True,
                    "response.removed",
                    "Response status '%s' removed" % status,
                    method=method,
                    path=path,
                    location=location,
                )
                continue
            b_r = self._deref_or_warn(self.base, b_raw, method, path, location)
            h_r = self._deref_or_warn(self.head, h_resp[status], method, path, location)
            if not isinstance(b_r, dict) or not isinstance(h_r, dict):
                continue
            self._diff_content(
                b_r.get("content"),
                h_r.get("content"),
                "response",
                "response",
                method,
                path,
                location,
                "response %s" % status,
            )

        for status in h_resp:
            if str(status).startswith("x-"):
                continue
            if status not in b_resp:
                self.add(
                    False,
                    "response.added",
                    "New response status '%s' added" % status,
                    method=method,
                    path=path,
                    location="responses.%s" % status,
                )

    # ---------------------------------------------------------------- schema

    def _resolve_schema(self, doc, schema, method, path, location):
        if not isinstance(schema, dict):
            return None
        try:
            resolved, _ = doc.deref(schema)
        except RefError as exc:
            self._ref_warning(exc, method, path, location)
            return None
        return resolved if isinstance(resolved, dict) else None

    @staticmethod
    def _merge_schema_maps(first, second):
        merged = dict(first)
        for key, value in second.items():
            if key == "properties" and isinstance(merged.get("properties"), dict) and isinstance(value, dict):
                props = dict(merged["properties"])
                props.update(value)
                merged["properties"] = props
            elif key == "required" and isinstance(merged.get("required"), list) and isinstance(value, list):
                req = list(merged["required"])
                for item in value:
                    if item not in req:
                        req.append(item)
                merged["required"] = req
            else:
                merged[key] = value
        return merged

    def _flatten(self, doc, node, method, path, location, seen_refs=None, depth=0):
        """Merge allOf members (dereferenced) into a single schema view."""
        if not isinstance(node, dict):
            return {}
        seen_refs = seen_refs or frozenset()
        members = []
        all_of = node.get("allOf")
        if isinstance(all_of, list) and depth <= MAX_SCHEMA_DEPTH:
            for member in all_of:
                ref = member.get("$ref") if isinstance(member, dict) else None
                if isinstance(ref, str):
                    if ref in seen_refs:
                        continue
                    seen_refs = seen_refs | {ref}
                resolved = self._resolve_schema(doc, member, method, path, location)
                if resolved is not None:
                    members.append(self._flatten(doc, resolved, method, path, location, seen_refs, depth + 1))
        merged = {}
        for member in members:
            merged = self._merge_schema_maps(merged, member)
        own = {k: v for k, v in node.items() if k != "allOf"}
        return self._merge_schema_maps(merged, own)

    def _diff_schema(
        self,
        b_schema,
        h_schema,
        direction,
        method,
        path,
        location,
        label,
        depth=0,
        stack=None,
    ):
        if depth > MAX_SCHEMA_DEPTH:
            return
        stack = stack or frozenset()

        b_ref = b_schema.get("$ref") if isinstance(b_schema, dict) and isinstance(b_schema.get("$ref"), str) else None
        h_ref = h_schema.get("$ref") if isinstance(h_schema, dict) and isinstance(h_schema.get("$ref"), str) else None
        if b_ref or h_ref:
            pair = (b_ref, h_ref, direction)
            if pair in stack:
                return  # recursive schema already being compared on this path
            stack = stack | {pair}

        rb = self._resolve_schema(self.base, b_schema, method, path, location)
        rh = self._resolve_schema(self.head, h_schema, method, path, location)

        if rb is None and rh is None:
            return
        if rb is None:
            if direction == "request":
                self.add(
                    True,
                    "schema.added",
                    "Schema added, constraining previously unconstrained input for %s" % label,
                    method=method,
                    path=path,
                    location=location,
                )
            else:
                self.add(
                    False,
                    "schema.added",
                    "Schema added for %s" % label,
                    method=method,
                    path=path,
                    location=location,
                )
            return
        if rh is None:
            if direction == "request":
                self.add(
                    False,
                    "schema.removed",
                    "Schema removed for %s (input constraint relaxed)" % label,
                    method=method,
                    path=path,
                    location=location,
                )
            else:
                self.add(
                    True,
                    "schema.removed",
                    "Schema removed for %s" % label,
                    method=method,
                    path=path,
                    location=location,
                )
            return

        rb = self._flatten(self.base, rb, method, path, location)
        rh = self._flatten(self.head, rh, method, path, location)

        # --- type -----------------------------------------------------------
        b_types = _type_set(rb)
        h_types = _type_set(rh)
        if b_types is not None or h_types is not None:
            if b_types is None and h_types is not None:
                if direction == "request" and h_types != {"null"}:
                    self.add(
                        True,
                        "schema.type_changed",
                        "Schema type narrowed from unconstrained to %s for %s" % (_fmt_types(h_types), label),
                        method=method,
                        path=path,
                        location=location,
                    )
            elif b_types is not None and h_types is None:
                if direction == "response":
                    self.add(
                        True,
                        "schema.type_changed",
                        "Schema type widened from %s to unconstrained for %s" % (_fmt_types(b_types), label),
                        method=method,
                        path=path,
                        location=location,
                    )
            elif b_types != h_types:
                self.add(
                    True,
                    "schema.type_changed",
                    "Schema type changed from %s to %s for %s" % (_fmt_types(b_types), _fmt_types(h_types), label),
                    method=method,
                    path=path,
                    location=location,
                )

        # --- enum -----------------------------------------------------------
        b_enum = rb.get("enum") if isinstance(rb.get("enum"), list) else None
        h_enum = rh.get("enum") if isinstance(rh.get("enum"), list) else None
        if b_enum is not None and h_enum is not None:
            b_values = {_json_key(v): v for v in b_enum}
            h_values = {_json_key(v): v for v in h_enum}
            removed = [b_values[k] for k in b_values if k not in h_values]
            added = [h_values[k] for k in h_values if k not in b_values]
            if removed:
                self.add(
                    True,
                    "schema.enum_narrowed",
                    "Enum values removed from %s: %s" % (label, ", ".join(str(v) for v in removed)),
                    method=method,
                    path=path,
                    location=location,
                )
            if added:
                self.add(
                    False,
                    "schema.enum_expanded",
                    "Enum values added to %s: %s" % (label, ", ".join(str(v) for v in added)),
                    method=method,
                    path=path,
                    location=location,
                )
        elif b_enum is not None and h_enum is None:
            breaking = direction == "response"
            self.add(
                breaking,
                "schema.enum_removed",
                "Enum constraint removed from %s" % label,
                method=method,
                path=path,
                location=location,
            )
        elif b_enum is None and h_enum is not None:
            breaking = direction == "request"
            self.add(
                breaking,
                "schema.enum_added",
                "Enum constraint added to %s (%d values)" % (label, len(h_enum)),
                method=method,
                path=path,
                location=location,
            )

        # --- properties / required -----------------------------------------
        b_props = rb.get("properties") if isinstance(rb.get("properties"), dict) else {}
        h_props = rh.get("properties") if isinstance(rh.get("properties"), dict) else {}
        b_req = set(x for x in rb.get("required") if isinstance(x, str)) if isinstance(rb.get("required"), list) else set()
        h_req = set(x for x in rh.get("required") if isinstance(x, str)) if isinstance(rh.get("required"), list) else set()

        for name in b_props:
            prop_location = "%s.properties.%s" % (location, name)
            prop_label = "field '%s' of %s" % (name, label)
            if name not in h_props:
                if name in b_req:
                    self.add(
                        True,
                        "schema.required_field_removed",
                        "Required field '%s' removed from %s" % (name, label),
                        method=method,
                        path=path,
                        location=prop_location,
                    )
                else:
                    self.add(
                        True,
                        "schema.property_removed",
                        "Field '%s' removed from %s" % (name, label),
                        method=method,
                        path=path,
                        location=prop_location,
                    )
                continue
            self._diff_schema(
                b_props[name],
                h_props[name],
                direction,
                method,
                path,
                prop_location,
                prop_label,
                depth + 1,
                stack,
            )

        for name in b_props:
            if name not in h_props:
                continue
            if name in b_req and name not in h_req:
                if direction == "response":
                    self.add(
                        True,
                        "schema.required_field_removed",
                        "Field '%s' of %s is no longer guaranteed (removed from required)" % (name, label),
                        method=method,
                        path=path,
                        location="%s.required" % location,
                    )
                else:
                    self.add(
                        False,
                        "schema.required_field_relaxed",
                        "Field '%s' of %s changed from required to optional" % (name, label),
                        method=method,
                        path=path,
                        location="%s.required" % location,
                    )
            elif name not in b_req and name in h_req:
                if direction == "request":
                    self.add(
                        True,
                        "schema.required_field_added",
                        "Field '%s' of %s changed from optional to required" % (name, label),
                        method=method,
                        path=path,
                        location="%s.required" % location,
                    )
                else:
                    self.add(
                        False,
                        "schema.required_field_added",
                        "Response field '%s' of %s is now guaranteed (added to required)" % (name, label),
                        method=method,
                        path=path,
                        location="%s.required" % location,
                    )

        for name in h_props:
            if name in b_props:
                continue
            prop_location = "%s.properties.%s" % (location, name)
            if direction == "request" and name in h_req:
                self.add(
                    True,
                    "schema.required_field_added",
                    "New required field '%s' added to %s" % (name, label),
                    method=method,
                    path=path,
                    location=prop_location,
                )
            else:
                suffix = " (required)" if name in h_req else ""
                self.add(
                    False,
                    "schema.field_added",
                    "New field '%s' added to %s%s" % (name, label, suffix),
                    method=method,
                    path=path,
                    location=prop_location,
                )

        # --- items (arrays) -------------------------------------------------
        b_items = rb.get("items")
        h_items = rh.get("items")
        if isinstance(b_items, dict) and isinstance(h_items, dict):
            self._diff_schema(
                b_items,
                h_items,
                direction,
                method,
                path,
                location + ".items",
                label + "[]",
                depth + 1,
                stack,
            )
        elif isinstance(b_items, dict) and not isinstance(h_items, dict):
            self.add(
                True,
                "schema.items_removed",
                "Array item schema removed for %s" % label,
                method=method,
                path=path,
                location=location + ".items",
            )

        # --- additionalProperties ------------------------------------------
        b_ap = rb.get("additionalProperties")
        h_ap = rh.get("additionalProperties")
        if b_ap is not False and h_ap is False:
            if direction == "request":
                self.add(
                    True,
                    "schema.additional_properties_restricted",
                    "Additional properties are no longer allowed for %s" % label,
                    method=method,
                    path=path,
                    location=location + ".additionalProperties",
                )
        elif b_ap is False and h_ap is not False:
            self.add(
                False,
                "schema.additional_properties_relaxed",
                "Additional properties are now allowed for %s" % label,
                method=method,
                path=path,
                location=location + ".additionalProperties",
            )

        # --- oneOf / anyOf --------------------------------------------------
        for keyword in ("oneOf", "anyOf"):
            b_list = rb.get(keyword) if isinstance(rb.get(keyword), list) else None
            h_list = rh.get(keyword) if isinstance(rh.get(keyword), list) else None
            if b_list and h_list:
                if len(h_list) < len(b_list):
                    self.add(
                        True,
                        "schema.%s_reduced" % keyword,
                        "%s options reduced from %d to %d for %s" % (keyword, len(b_list), len(h_list), label),
                        method=method,
                        path=path,
                        location="%s.%s" % (location, keyword),
                    )
                elif len(h_list) > len(b_list):
                    self.add(
                        False,
                        "schema.%s_expanded" % keyword,
                        "%s options expanded from %d to %d for %s" % (keyword, len(b_list), len(h_list), label),
                        method=method,
                        path=path,
                        location="%s.%s" % (location, keyword),
                    )
                for index in range(min(len(b_list), len(h_list))):
                    self._diff_schema(
                        b_list[index],
                        h_list[index],
                        direction,
                        method,
                        path,
                        "%s.%s[%d]" % (location, keyword, index),
                        "%s.%s[%d]" % (label, keyword, index),
                        depth + 1,
                        stack,
                    )
            elif b_list and not h_list:
                self.add(
                    True,
                    "schema.%s_removed" % keyword,
                    "%s definition removed for %s" % (keyword, label),
                    method=method,
                    path=path,
                    location="%s.%s" % (location, keyword),
                )
            elif h_list and not b_list:
                breaking = direction == "request"
                self.add(
                    breaking,
                    "schema.%s_added" % keyword,
                    "%s definition added for %s (%d options)" % (keyword, label, len(h_list)),
                    method=method,
                    path=path,
                    location="%s.%s" % (location, keyword),
                )


# ----------------------------------------------------------------- loading

def load_document(path_str):
    path = Path(path_str)
    if not path.exists():
        raise OpenApiError("file not found: %s" % path_str)
    if not path.is_file():
        raise OpenApiError("not a file: %s" % path_str)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OpenApiError("cannot read %s: %s" % (path_str, exc))
    except UnicodeDecodeError as exc:
        raise OpenApiError("cannot decode %s as UTF-8: %s" % (path_str, exc))
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise OpenApiError(
            "invalid JSON in %s: %s (line %d, column %d)" % (path_str, exc.msg, exc.lineno, exc.colno)
        )
    if not isinstance(data, dict):
        raise OpenApiError("top-level JSON value in %s must be an object" % path_str)
    version = data.get("openapi")
    if not isinstance(version, str) or not version.startswith("3."):
        raise OpenApiError(
            "%s is not an OpenAPI 3.x document (top-level 'openapi' field must start with '3.')" % path_str
        )
    if "paths" in data and not isinstance(data["paths"], dict):
        raise OpenApiError("'paths' in %s must be an object" % path_str)
    return Document(data, path_str)


# ---------------------------------------------------------------- rendering

def _finding_line(finding):
    scope = ""
    if finding.get("method") and finding.get("path"):
        scope = "%s %s " % (finding["method"], finding["path"])
    elif finding.get("path"):
        scope = "%s " % finding["path"]
    location = " (%s)" % finding["location"] if finding.get("location") else ""
    return "- [%s] %s— %s%s" % (finding["code"], scope, finding["message"], location)


def render_text(result):
    breaking = [f for f in result["findings"] if f["breaking"]]
    non_breaking = [f for f in result["findings"] if not f["breaking"]]
    lines = ["OpenAPI diff: %s -> %s" % (result["base"], result["head"]), ""]
    lines.append("BREAKING CHANGES (%d)" % len(breaking))
    if breaking:
        lines.extend("  " + _finding_line(f) for f in breaking)
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("NON-BREAKING CHANGES (%d)" % len(non_breaking))
    if non_breaking:
        lines.extend("  " + _finding_line(f) for f in non_breaking)
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append(
        "openapi-diff-guard: %d breaking, %d non-breaking — result: %s"
        % (len(breaking), len(non_breaking), "FAIL" if breaking else "PASS")
    )
    return "\n".join(lines)


def _md_cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_markdown(result):
    breaking = [f for f in result["findings"] if f["breaking"]]
    non_breaking = [f for f in result["findings"] if not f["breaking"]]
    lines = ["# OpenAPI Diff Report", ""]
    lines.append("- Base: `%s`" % result["base"])
    lines.append("- Head: `%s`" % result["head"])
    lines.append("- Result: **%s** (%d breaking, %d non-breaking)" % (result["status"].upper(), len(breaking), len(non_breaking)))
    lines.append("")

    for title, items in (("Breaking Changes", breaking), ("Non-Breaking Changes", non_breaking)):
        lines.append("## %s (%d)" % (title, len(items)))
        lines.append("")
        if items:
            lines.append("| Method | Path | Code | Detail |")
            lines.append("|--------|------|------|--------|")
            for f in items:
                detail = f["message"]
                if f.get("location"):
                    detail += " `%s`" % f["location"]
                lines.append(
                    "| %s | %s | `%s` | %s |"
                    % (
                        _md_cell(f.get("method", "-")),
                        _md_cell("`%s`" % f["path"] if f.get("path") else "-"),
                        _md_cell(f["code"]),
                        _md_cell(detail),
                    )
                )
        else:
            lines.append("_None._")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_result(base_path, head_path, findings):
    breaking = sum(1 for f in findings if f["breaking"])
    non_breaking = len(findings) - breaking
    return {
        "ok": breaking == 0,
        "status": "pass" if breaking == 0 else "fail",
        "version": VERSION,
        "base": base_path,
        "head": head_path,
        "counts": {"breaking": breaking, "non_breaking": non_breaking, "total": len(findings)},
        "findings": findings,
    }


# --------------------------------------------------------------------- CLI

def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="openapi_diff.py",
        description="Compare two OpenAPI 3.x JSON specs and flag breaking changes.",
    )
    parser.add_argument("base", nargs="?", help="Base (old) OpenAPI 3.x JSON file")
    parser.add_argument("head", nargs="?", help="Head (new) OpenAPI 3.x JSON file")
    parser.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="Report format (default: text)",
    )
    parser.add_argument(
        "--ci",
        action="store_true",
        help="Exit 1 when at least one breaking change is found, 0 otherwise",
    )
    parser.add_argument("--version", action="version", version="openapi-diff-guard %s" % VERSION)
    args = parser.parse_args(argv)

    if not args.base or not args.head:
        parser.error("both base and head OpenAPI JSON files are required")

    try:
        base = load_document(args.base)
        head = load_document(args.head)
        findings = DiffEngine(base, head).run()
    except OpenApiError as exc:
        sys.stderr.write("error: %s\n" % exc)
        if args.format == "json":
            sys.stdout.write(
                json.dumps({"ok": False, "status": "error", "error": str(exc), "findings": []}, ensure_ascii=False, indent=2)
                + "\n"
            )
        return 2

    result = build_result(args.base, args.head, findings)
    if args.format == "json":
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    elif args.format == "markdown":
        sys.stdout.write(render_markdown(result))
    else:
        sys.stdout.write(render_text(result) + "\n")

    if args.ci and result["counts"]["breaking"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
