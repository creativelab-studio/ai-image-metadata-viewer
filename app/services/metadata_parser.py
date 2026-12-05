import json
import os
import re


class MetadataParserMixin:
    def parse_comfy_data(self, comfy_json):
        """Parse ComfyUI metadata into structured card data."""
        try:
            data = json.loads(comfy_json)
            pos, neg = "", ""
            params = {}
            sampler_node = None
            model_lines = []
            qwen_pos_candidate = ""
            qwen_neg_candidate = ""
            lora_infos = []
            seen_loras = set()
            raw_param_candidates = []

            def add_model_line(line: str):
                if line and line not in model_lines:
                    model_lines.append(line)

            def add_param(key: str, value):
                if value is None:
                    return
                value = resolve_param_value(value, key)
                if value is None:
                    return
                value_str = str(value).strip()
                if not value_str:
                    return
                params[key] = value_str

            def format_weight(value):
                if value is None:
                    return None
                try:
                    return f"{float(value):.1f}"
                except (TypeError, ValueError):
                    value_str = str(value).strip()
                    return value_str or None

            def is_node_ref(value):
                return (
                    isinstance(value, (list, tuple))
                    and len(value) >= 2
                    and str(value[0]) in data
                    and isinstance(value[1], int)
                )

            def clean_lora_name(value):
                if value is None or is_node_ref(value) or isinstance(value, dict):
                    return ""
                name = str(value).strip()
                if not name or re.fullmatch(r"\[['\"][^'\"]+['\"],\s*\d+\]", name):
                    return ""
                return name

            def add_lora_info(name, strength_model=None, strength_clip=None, strength=None):
                name = clean_lora_name(name)
                if not name:
                    return

                parts = [name]
                sm = format_weight(strength_model)
                sc = format_weight(strength_clip)
                s = format_weight(strength)
                if sm is not None:
                    parts.append(f"model: {sm}")
                if sc is not None:
                    parts.append(f"clip: {sc}")
                if sm is None and sc is None and s is not None:
                    parts.append(f"strength: {s}")

                lora_line = " | ".join(parts)
                if lora_line not in seen_loras:
                    seen_loras.add(lora_line)
                    lora_infos.append(lora_line)

            def get_node(ref):
                if isinstance(ref, (list, tuple)) and ref:
                    return data.get(str(ref[0]), {}) or {}
                return {}

            def resolve_param_value(value, target_key=None, visited=None):
                if value is None or isinstance(value, dict):
                    return None
                if not is_node_ref(value):
                    if isinstance(value, (list, tuple)):
                        return None
                    return value

                node_id = str(value[0])
                if visited is None:
                    visited = set()
                if node_id in visited:
                    return None
                visited.add(node_id)

                node = data.get(node_id, {}) or {}
                inputs = node.get('inputs', {}) or {}
                if not inputs:
                    return None

                preferred_keys = {
                    'seed': ('seed', 'noise_seed', 'rand_seed', 'value', 'int', 'integer', 'number'),
                    'steps': ('steps', 'num_steps', 'value', 'int', 'integer', 'number'),
                    'cfg': ('cfg', 'cfg_scale', 'guidance', 'guidance_scale', 'value', 'float', 'number'),
                    'sampler_name': ('sampler_name', 'sampler', 'value', 'text', 'string'),
                    'scheduler': ('scheduler', 'scheduler_name', 'value', 'text', 'string'),
                    'denoise': ('denoise', 'denoise_strength', 'value', 'float', 'number'),
                }
                for key in preferred_keys.get(target_key, ()):
                    if key in inputs:
                        resolved = resolve_param_value(inputs.get(key), target_key, visited)
                        if resolved is not None:
                            return resolved

                ctype_lower = str(node.get('class_type', '')).lower()
                if any(token in ctype_lower for token in ('primitive', 'value', 'number', 'integer', 'float', 'string')):
                    for candidate in inputs.values():
                        resolved = resolve_param_value(candidate, target_key, visited)
                        if resolved is not None:
                            return resolved
                return None

            def extract_prompt_text(ref, visited=None):
                if not isinstance(ref, (list, tuple)) or not ref:
                    return ""
                node_id = str(ref[0])
                if visited is None:
                    visited = set()
                if node_id in visited:
                    return ""
                visited.add(node_id)

                node = data.get(node_id, {}) or {}
                ctype_lower = str(node.get('class_type', '')).lower()
                if 'conditioningzeroout' in ctype_lower or (
                    'conditioning' in ctype_lower and 'zero' in ctype_lower
                ):
                    return ""
                inputs = node.get('inputs', {}) or {}

                for text_key in ('populated_text', 'text', 'prompt', 'positive_prompt', 'negative_prompt', 'string', 'value'):
                    value = inputs.get(text_key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
                    if isinstance(value, (list, tuple)) and value:
                        nested_text = extract_prompt_text(value, visited)
                        if nested_text:
                            return nested_text

                for ref_key in ('text', 'prompt', 'positive', 'negative', 'conditioning', 'cond', 'clip'):
                    nested = inputs.get(ref_key)
                    if isinstance(nested, (list, tuple)) and nested:
                        nested_text = extract_prompt_text(nested, visited)
                        if nested_text:
                            return nested_text

                for value in inputs.values():
                    if isinstance(value, (list, tuple)) and value:
                        nested_text = extract_prompt_text(value, visited)
                        if nested_text:
                            return nested_text

                return ""

            def resolve_switch_choice(value):
                resolved = resolve_param_value(value)
                if isinstance(resolved, bool):
                    return resolved
                if isinstance(resolved, (int, float)):
                    return bool(resolved)
                if isinstance(resolved, str):
                    normalized = resolved.strip().lower()
                    if normalized in ('true', 'yes', 'on', '1'):
                        return True
                    if normalized in ('false', 'no', 'off', '0'):
                        return False
                return None

            def collect_active_node_ids():
                roots = []
                for node_id, node in data.items():
                    ctype = re.sub(r'[^a-z0-9]', '', str(node.get('class_type', '')).lower())
                    if any(token in ctype for token in ('saveimage', 'imagesaver', 'previewimage')):
                        roots.append(str(node_id))

                if not roots:
                    for node_id, node in data.items():
                        ctype = str(node.get('class_type', '')).lower()
                        if 'ksampler' in ctype or ('sampler' in ctype and ('advanced' in ctype or 'custom' in ctype)):
                            roots.append(str(node_id))

                active_ids = set()
                pending = list(roots)
                while pending:
                    node_id = pending.pop()
                    if node_id in active_ids:
                        continue
                    node = data.get(node_id, {}) or {}
                    if not node:
                        continue
                    active_ids.add(node_id)

                    inputs = node.get('inputs', {}) or {}
                    ctype_lower = str(node.get('class_type', '')).lower()
                    values = list(inputs.values())
                    if 'switch' in ctype_lower:
                        control = inputs.get('switch', inputs.get('condition', inputs.get('boolean')))
                        choice = resolve_switch_choice(control)
                        if choice is not None:
                            selected_keys = ('on_true', 'true') if choice else ('on_false', 'false')
                            values = [control]
                            values.extend(inputs.get(key) for key in selected_keys if key in inputs)

                    for value in values:
                        if is_node_ref(value):
                            pending.append(str(value[0]))

                return active_ids

            active_node_ids = collect_active_node_ids()

            # Keep Parameters aligned with the stable main.py: sampler-related fields only.
            alias_map = {
                'seed': 'seed',
                'noise_seed': 'seed',
                'rand_seed': 'seed',
                'steps': 'steps',
                'num_steps': 'steps',
                'cfg': 'cfg',
                'cfg_scale': 'cfg',
                'guidance': 'cfg',
                'guidance_scale': 'cfg',
                'sampler_name': 'sampler_name',
                'sampler': 'sampler_name',
                'scheduler': 'scheduler',
                'denoise': 'denoise',
                'denoise_strength': 'denoise',
            }

            def collect_from_node(node, node_id=None):
                nonlocal sampler_node, qwen_pos_candidate, qwen_neg_candidate
                if not node:
                    return

                ctype = node.get('class_type', '')
                inputs = node.get('inputs', {}) or {}
                ctype_lower = ctype.lower()

                if 'checkpointloader' in ctype_lower or ('checkpoint' in ctype_lower and 'loader' in ctype_lower):
                    name = inputs.get('ckpt_name') or inputs.get('model_name') or inputs.get('ckpt_path') or ''
                    if name:
                        add_model_line(f"Checkpoint: {name}")

                if 'unet' in ctype_lower:
                    name = inputs.get('unet_name') or inputs.get('model') or inputs.get('name') or ''
                    if name:
                        add_model_line(f"Diffusion Model: {name}")

                if 'lora' in ctype_lower and (not active_node_ids or str(node_id) in active_node_ids):
                    for value in inputs.values():
                        if isinstance(value, dict) and value.get('on') is True:
                            add_lora_info(
                                value.get('lora') or value.get('lora_name') or value.get('name'),
                                strength_model=value.get('strength_model'),
                                strength_clip=value.get('strength_clip'),
                                strength=value.get('strength'),
                            )

                    add_lora_info(
                        inputs.get('lora_name') or inputs.get('lora') or inputs.get('name'),
                        strength_model=inputs.get('strength_model'),
                        strength_clip=inputs.get('strength_clip'),
                        strength=inputs.get('strength'),
                    )

                if 'qwen' in ctype_lower:
                    p = inputs.get('prompt') or inputs.get('text') or ""
                    n = inputs.get('negative_prompt') or inputs.get('negative') or ""
                    if isinstance(p, str) and p.strip():
                        qwen_pos_candidate = p.strip()
                    if isinstance(n, str) and n.strip():
                        qwen_neg_candidate = n.strip()

                if 'ksampler' in ctype_lower or ('sampler' in ctype_lower and ('advanced' in ctype_lower or 'custom' in ctype_lower)):
                    sampler_node = node

                local_bits = []
                for source_key, target_key in alias_map.items():
                    if source_key in inputs:
                        value = inputs.get(source_key)
                        add_param(target_key, value)
                        if not isinstance(value, (list, tuple, dict)):
                            local_bits.append(f"{target_key}: {value}")

                if local_bits and any(k in ctype_lower for k in ('sampler', 'scheduler', 'guidance', 'noise')):
                    raw_line = f"{ctype}: " + ", ".join(local_bits)
                    if raw_line not in raw_param_candidates:
                        raw_param_candidates.append(raw_line)

            for node_id, node in data.items():
                collect_from_node(node, node_id)

            for _, node in data.items():
                ctype_lower = str(node.get('class_type', '')).lower()
                if 'image saver metadata' not in ctype_lower:
                    continue
                inputs = node.get('inputs', {}) or {}
                saver_pos = extract_prompt_text(inputs.get('positive'))
                saver_neg = extract_prompt_text(inputs.get('negative'))
                if saver_pos:
                    pos = saver_pos
                if saver_neg:
                    neg = saver_neg
                break

            if sampler_node:
                sampler_inputs = sampler_node.get('inputs', {}) or {}
                if not pos:
                    pos = extract_prompt_text(sampler_inputs.get('positive')) or pos
                if not neg:
                    neg = extract_prompt_text(sampler_inputs.get('negative')) or neg

                for ref_key in ('noise', 'sampler', 'sigmas', 'latent_image', 'model', 'vae', 'guider'):
                    ref = sampler_inputs.get(ref_key)
                    ref_id = str(ref[0]) if is_node_ref(ref) else None
                    collect_from_node(get_node(ref), ref_id)

            clip_texts = []
            titled_pos = ""
            titled_neg = ""
            for _, node in data.items():
                if 'cliptextencode' in node.get('class_type', '').lower():
                    raw_prompt_text = (node.get('inputs', {}) or {}).get('text', '')
                    prompt_text = ""
                    if isinstance(raw_prompt_text, str) and raw_prompt_text.strip():
                        prompt_text = raw_prompt_text.strip()
                    elif isinstance(raw_prompt_text, (list, tuple)) and raw_prompt_text:
                        prompt_text = extract_prompt_text(raw_prompt_text)

                    if prompt_text:
                        clip_texts.append(prompt_text)
                        title = ((node.get('_meta') or {}).get('title') or '').lower()
                        if 'positive' in title and not titled_pos:
                            titled_pos = prompt_text
                        elif 'negative' in title and not titled_neg:
                            titled_neg = prompt_text

            if titled_pos:
                pos = titled_pos
            if titled_neg:
                neg = titled_neg

            if not pos and clip_texts:
                pos = clip_texts[0]
            if not neg and len(clip_texts) > 1:
                neg = clip_texts[-1]

            if (not pos) and qwen_pos_candidate:
                pos = qwen_pos_candidate
            if (not neg) and qwen_neg_candidate:
                neg = qwen_neg_candidate

            param_pairs = self.normalize_parameter_pairs(params)

            return {
                'models': model_lines,
                'loras': lora_infos,
                'positive': pos,
                'negative': neg,
                'parameters': param_pairs,
            }
        except Exception:
            return {
                'models': [],
                'loras': [],
                'positive': '',
                'negative': '',
                'parameters': [],
                'empty_message': self.tr('comfy_err'),
            }

    def normalize_parameter_pairs(self, params):
        if isinstance(params, dict):
            raw_items = list(params.items())
        else:
            raw_items = list(params or [])

        formatted = []
        seen = set()
        order = ['seed', 'steps', 'cfg', 'cfg scale', 'sampler_name', 'sampler', 'scheduler', 'denoise']

        def display_key(key):
            key_str = str(key).strip()
            lowered = key_str.lower()
            mapping = {
                'cfg': 'Cfg',
                'cfg scale': 'Cfg',
                'sampler_name': 'Sampler_name',
                'sampler': 'Sampler_name',
                'seed': 'Seed',
                'steps': 'Steps',
                'scheduler': 'Scheduler',
                'denoise': 'Denoise',
                'details': 'Details',
                'raw': 'Details',
                'raw parameters': 'Details',
            }
            return mapping.get(lowered, key_str.replace('_', ' ').title())

        indexed = {str(k).strip().lower(): v for k, v in raw_items if str(v).strip()}
        for key in order:
            if key == 'size':
                seen.add(key)
                continue
            if key in indexed and key not in seen:
                formatted.append((display_key(key), str(indexed[key])))
                seen.add(key)

        for key, value in raw_items:
            key_str = str(key).strip()
            lowered = key_str.lower()
            value_str = str(value).strip()
            if not value_str or lowered in seen or lowered in ('civitai resources', 'lora hashes', 'size'):
                continue
            formatted.append((display_key(key_str), value_str))
            seen.add(lowered)

        return formatted

    def extract_civitai_resources(self, text: str):
        if not text:
            return [], text

        marker = "civitai resources:"
        lower = text.lower()
        idx = lower.find(marker)
        if idx == -1:
            return [], text

        value_start = idx + len(marker)
        while value_start < len(text) and text[value_start].isspace():
            value_start += 1

        if value_start >= len(text) or text[value_start] != '[':
            return [], text

        depth = 0
        in_string = False
        escape = False
        value_end = value_start
        for pos in range(value_start, len(text)):
            ch = text[pos]
            if in_string:
                if escape:
                    escape = False
                elif ch == '\\':
                    escape = True
                elif ch == '"':
                    in_string = False
                continue

            if ch == '"':
                in_string = True
            elif ch == '[':
                depth += 1
            elif ch == ']':
                depth -= 1
                if depth == 0:
                    value_end = pos + 1
                    break

        if value_end <= value_start:
            return [], text

        raw_json = text[value_start:value_end]
        model_lines = []
        try:
            resources = json.loads(raw_json)
            if isinstance(resources, list):
                for item in resources:
                    if not isinstance(item, dict):
                        continue
                    air = str(item.get('air') or '').lower()
                    if 'checkpoint' not in air and item.get('type') not in ('checkpoint', 'Checkpoint'):
                        continue
                    model_name = str(item.get('modelName') or '').strip()
                    version_name = str(item.get('versionName') or '').strip()
                    if model_name and version_name and model_name != version_name:
                        line = f"Civitai: {model_name} / {version_name}"
                    else:
                        line = f"Civitai: {model_name or version_name}"
                    if line.strip() != "Civitai:" and line not in model_lines:
                        model_lines.append(line)
        except Exception:
            model_lines = []

        remove_start = idx
        while remove_start > 0 and text[remove_start - 1] in ' ,':
            remove_start -= 1
        remove_end = value_end
        while remove_end < len(text) and text[remove_end] in ' ,':
            remove_end += 1
        cleaned = (text[:remove_start].rstrip(' ,') + ', ' + text[remove_end:].lstrip(' ,')).strip(' ,')
        return model_lines, cleaned

    def parse_parameter_pairs(self, text: str):
        if not text:
            return []

        pairs = []
        seen = set()

        def add_pair(key, value):
            key = str(key).strip()
            value = str(value).strip()
            if not key or not value:
                return
            sig = (key.lower(), value)
            if sig in seen:
                return
            seen.add(sig)
            pairs.append((key, value))

        def merge_prompt_fragments(items):
            known_keys = {
                'steps', 'sampler', 'sampler_name', 'scheduler', 'schedule type', 'cfg',
                'cfg scale', 'seed', 'size', 'model', 'model hash', 'vae', 'vae hash',
                'denoising strength', 'clip skip', 'hires prompt', 'hires upscale',
                'hires steps', 'hires upscaler', 'version', 'lora hashes',
            }
            prompt_keys = {'hires prompt', 'prompt', 'positive prompt', 'negative prompt'}
            merged = []
            for key, value in items:
                lowered = str(key).strip().lower()
                if (
                    merged
                    and lowered not in known_keys
                    and str(merged[-1][0]).strip().lower() in prompt_keys
                ):
                    prev_key, prev_value = merged[-1]
                    merged[-1] = (prev_key, f"{prev_value}, {key}: {value}")
                else:
                    merged.append((key, value))
            return merged

        # Preferred split: only break on commas that look like the next key starts.
        pattern = re.compile(r',\s*(?=[A-Za-z][A-Za-z0-9 _\-/]*\s*:)')
        parts = [part.strip() for part in pattern.split(text) if part.strip()]
        for part in parts:
            if ':' not in part:
                continue
            key, value = part.split(':', 1)
            add_pair(key, value)

        if pairs:
            return merge_prompt_fragments(pairs)

        # Fallback: plain comma split for looser parameter strings.
        for chunk in [part.strip() for part in text.split(',') if part.strip()]:
            if ':' not in chunk:
                continue
            key, value = chunk.split(':', 1)
            add_pair(key, value)

        if pairs:
            return merge_prompt_fragments(pairs)

        # Final fallback: keep the raw parameter line instead of dropping it.
        if ':' in text:
            first_key, first_value = text.split(':', 1)
            if first_key.strip() and first_value.strip():
                add_pair(first_key, first_value)
        elif text.strip():
            add_pair('Details', text.strip())

        return merge_prompt_fragments(pairs)

    def _metadata_text_value(self, value):
        if isinstance(value, str):
            return value
        if isinstance(value, bytes):
            for encoding in ('utf-8', 'utf-16', 'latin-1'):
                try:
                    text = value.decode(encoding, errors='ignore')
                    if text:
                        return text
                except Exception:
                    continue
        return ""

    def _find_comfy_prompt_text(self, img):
        sources = []
        try:
            sources.extend((img.info or {}).values())
        except Exception:
            pass
        try:
            sources.extend(img.getexif().values())
        except Exception:
            pass

        for value in sources:
            text = self._metadata_text_value(value).strip()
            if text.startswith('prompt:'):
                return text[len('prompt:'):]
        return ""

    def _exif_float(self, value):
        if value is None:
            return None
        try:
            if isinstance(value, (tuple, list)) and len(value) == 2 and value[1]:
                return float(value[0]) / float(value[1])
            return float(value)
        except Exception:
            return None

    def _exif_text(self, value):
        if value is None:
            return ""
        text = self._metadata_text_value(value) if isinstance(value, (str, bytes)) else str(value)
        return text.replace("\x00", "").strip()

    def parse_exif_data(self, img):
        """Extract human-readable camera & shooting EXIF metadata for regular photos."""
        camera_lines = []
        exif_params = []
        try:
            exif = img.getexif()
            if not exif:
                return camera_lines, exif_params
            try:
                exif_ifd = exif.get_ifd(0x8769) or {}
            except Exception:
                exif_ifd = {}

            make = self._exif_text(exif.get(271))
            model = self._exif_text(exif.get(272))
            if make and model:
                camera_name = model if model.lower().startswith(make.lower()) else f"{make} {model}"
            else:
                camera_name = model or make
            if camera_name:
                camera_lines.append(f"Camera: {camera_name}")

            lens_model = self._exif_text(exif_ifd.get(42036)) or self._exif_text(exif.get(42036))
            if lens_model:
                camera_lines.append(f"Lens: {lens_model}")

            software = self._exif_text(exif.get(305))
            if software and not software.lower().startswith("prompt:"):
                camera_lines.append(f"Software: {software}")

            focal = self._exif_float(exif_ifd.get(37386) or exif.get(37386))
            focal_35 = self._exif_float(exif_ifd.get(41989) or exif.get(41989))
            if focal is not None and focal > 0:
                focal_str = f"{focal:g} mm" if abs(focal - round(focal)) < 0.05 else f"{focal:.1f} mm"
                if focal_35 is not None and focal_35 > 0 and abs(focal_35 - focal) >= 1.5:
                    focal_str = f"{focal_str}\n({int(round(focal_35))} mm eq.)"
                exif_params.append(("Focal Length", focal_str))
            elif focal_35 is not None and focal_35 > 0:
                exif_params.append(("Focal Length", f"{int(round(focal_35))} mm"))

            fnum = self._exif_float(exif_ifd.get(33437) or exif.get(33437))
            if fnum is not None and fnum > 0:
                f_str = f"f/{fnum:.1f}".rstrip("0").rstrip(".")
                exif_params.append(("Aperture", f_str))

            exp = self._exif_float(exif_ifd.get(33434) or exif.get(33434))
            if exp is not None and exp > 0:
                if exp < 1.0:
                    denom = max(1, int(round(1.0 / exp)))
                    shutter_str = f"1/{denom} s"
                else:
                    shutter_str = f"{exp:.2f}".rstrip("0").rstrip(".") + " s"
                exif_params.append(("Shutter", shutter_str))

            iso_raw = exif_ifd.get(34855) or exif_ifd.get(34867) or exif.get(34855)
            if isinstance(iso_raw, (tuple, list)) and iso_raw:
                iso_raw = iso_raw[0]
            if iso_raw is not None:
                try:
                    iso_val = int(iso_raw)
                    if iso_val > 0:
                        exif_params.append(("ISO", str(iso_val)))
                except Exception:
                    pass

            ev = self._exif_float(exif_ifd.get(37380) or exif.get(37380))
            if ev is not None:
                if abs(ev) < 1e-3:
                    ev_str = "0 EV"
                else:
                    sign = "+" if ev > 0 else ""
                    ev_str = f"{sign}{ev:.1f} EV"
                exif_params.append(("Exposure Bias", ev_str))

            dt = (
                self._exif_text(exif_ifd.get(36867))
                or self._exif_text(exif_ifd.get(36868))
                or self._exif_text(exif.get(306))
            )
            if dt:
                if len(dt) >= 10 and dt[4] == ":" and dt[7] == ":":
                    dt = dt[:4] + "-" + dt[5:7] + "-" + dt[8:]
                exif_params.append(("Date Taken", dt))

            wb = exif_ifd.get(41987)
            if wb in (0, 1):
                exif_params.append(("White Balance", "Auto" if wb == 0 else "Manual"))

            flash = exif_ifd.get(37385)
            if isinstance(flash, int):
                exif_params.append(("Flash", "Fired" if (flash & 1) else "Off"))
        except Exception:
            pass
        return camera_lines, exif_params

    def parse_metadata(self, img, path, w, h):
        info = img.info
        filename = os.path.basename(path)
        index_text = ""
        if self.current_file_list and 0 <= self.current_index < len(self.current_file_list):
            index_text = f"{self.current_index + 1} / {len(self.current_file_list)}"

        metadata = {
            'summary': {
                'filename': filename,
                'resolution': f"{w} x {h} px",
                'index_text': index_text,
            },
            'models': [],
            'loras': [],
            'positive': '',
            'negative': '',
            'parameters': [],
            'exif_camera': [],
            'exif_params': [],
            'empty_message': self.tr('no_data_desc'),
        }

        if 'prompt' in info:
            metadata.update(self.parse_comfy_data(info['prompt']))
            return metadata

        comfy_prompt = self._find_comfy_prompt_text(img)
        if comfy_prompt:
            metadata.update(self.parse_comfy_data(comfy_prompt))
            return metadata

        if 'parameters' in info:
            param_text = info['parameters']
            parts = param_text.split("Negative prompt:")
            pos = parts[0].strip()
            neg = ""
            if len(parts) > 1:
                if "Steps:" in parts[1]:
                    neg = parts[1].split("Steps:")[0].strip()
                else:
                    neg = parts[1].strip()

            full_params = ""
            if "Steps:" in param_text:
                full_params = "Steps:" + param_text.split("Steps:", 1)[1].strip()

            model_name = ""
            if full_params:
                idx_m = full_params.find("Model:")
                if idx_m != -1:
                    after = full_params[idx_m + len("Model:"):].lstrip()
                    end_m = after.find(",")
                    if end_m != -1:
                        model_name = after[:end_m].strip()
                        full_params = (full_params[:idx_m].rstrip(" ,") + ", " + after[end_m + 1:].lstrip()).strip(" ,")
                    else:
                        model_name = after.strip()
                        full_params = full_params[:idx_m].rstrip(" ,")

            lora_list = []
            params_display = full_params
            if full_params:
                civitai_model_lines, params_display = self.extract_civitai_resources(params_display)
                if civitai_model_lines:
                    if model_name:
                        civitai_model_lines = [line for line in civitai_model_lines if model_name not in line]
                    model_resource_lines = civitai_model_lines
                else:
                    model_resource_lines = []
                lower = params_display.lower()
                idx = lower.find("lora:")
                if idx != -1:
                    cut_start = idx + len("lora:")
                    lora_part = params_display[cut_start:].strip(" ,")
                    lora_items = [s.strip() for s in lora_part.split(",") if s.strip()]
                    if lora_items:
                        lora_list = lora_items
                    params_display = params_display[:idx].rstrip(" ,")
            else:
                model_resource_lines = []

            param_pairs = self.parse_parameter_pairs(params_display)
            if params_display.strip() and not param_pairs:
                param_pairs = [('Details', params_display.strip())]
            metadata.update({
                'models': ([model_name] if model_name else []) + model_resource_lines,
                'loras': lora_list,
                'positive': pos,
                'negative': neg,
                'parameters': self.normalize_parameter_pairs(param_pairs),
            })
            return metadata

        exif_camera, exif_params = self.parse_exif_data(img)
        if exif_camera or exif_params:
            metadata['exif_camera'] = exif_camera
            metadata['exif_params'] = exif_params


        return metadata
