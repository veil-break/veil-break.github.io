#!/usr/bin/env python3
"""Sync the public pages from their three producers.

characters (veil-break/characters)      -> data/roster.json, characters/data/, characters/media/
design-system (veilbreak-design-system) -> vendor/veilbreak/gui/ (the @veilbreak/gui web kit dist)
arcade (the hub, veil-break/.github-private: docs/games/arcade/screenshots) -> assets/arcade/ (the landing's scenes)

The producers are sibling checkouts in a veilbreak workspace. Every output is a derived view: edit
the producers, then rerun this tool. `--check` writes nothing and exits 1 when any output is stale;
`--only <producer>` (repeatable) leaves the other producers' outputs alone.
Images are re-encoded only when their source bytes change (the manifest.json beside them), so
`--check` never depends on the local WebP encoder build, and it compares git lfs pointers by their oid, so it needs no
lfs objects either. Images need Pillow (`pip install pillow`).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
SLOTS = ('basic', 'active', 'signature', 'passive')
ROLES = ('breaker', 'striker', 'bastion', 'operator')
HYPOTHESIS_VARIANT = 'hypothesis-kit'
KIT_FILES = ('tokens.css', 'veilbreak.js')
# The cutouts carry a near-invisible alpha haze (1–11) around the figure; the web rendition drops it.
ALPHA_FLOOR = 12
WEBP_METHOD = 4  # 6 is ~5x slower for a few percent

# Selected artwork by manifest kind/role (never by hard-coded filename), and its web rendition.
ARTWORK = {
    'face': (('portrait', 'generated-face-closeup-v2'), (640, 640), 82),
    'thumb': (('portrait', 'generated-face-closeup-v2'), (256, 256), 78),
    'figure': (('figure', 'generated-full-body-v2'), (1024, 1536), 80),
    'dossier': (('concept-sheet', 'selected-dossier'), (1600, 1600), 80),
}

# The landing's scenes, in page order: arcade captures the hub keeps for the game's README (it has no manifest for
# them, so these are filenames). Each becomes the frame's shot and a small pre-blurred wash behind the frame.
ARCADE_SCREENSHOTS = 'docs/games/arcade/screenshots'
ARCADE_SCENES = ('deploy-open', 'battle-skill-drag', 'world-emerge', 'gui-route', 'boss-5', 'squad')
ARCADE_SHOT = ((780, 1688), 84)
ARCADE_WASH = ((156, 338), 60, 7)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode()


def first_existing(*candidates: Path) -> Path | None:
    return next((path for path in candidates if path.is_dir()), None)


def commit_of(root: Path, path: str | None = None) -> str:
    """HEAD, or the last commit that touched `path` (so a source that did not move keeps its record)."""
    command = ['git', '-C', str(root), 'log', '-1', '--format=%H', '--', path] if path else ['git', '-C', str(root), 'rev-parse', 'HEAD']
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    return result.stdout.strip() or 'unknown'


def lfs_pointer(data: bytes) -> bool:
    return data.startswith(b'version https://git-lfs.github.com/spec/')


def content_digest(data: bytes) -> str:
    """sha256 of the content; a git lfs pointer already names it (its oid), so no object fetch is needed to compare."""
    if lfs_pointer(data):
        match = re.search(rb'oid sha256:([0-9a-f]{64})', data)
        if match:
            return match.group(1).decode()
    return sha256(data)


class Outputs:
    """Collects every file the sync owns, then writes or checks them in one place."""

    def __init__(self) -> None:
        self.files: dict[Path, bytes] = {}
        self.owned_dirs: list[Path] = []

    def put(self, relative: str, data: bytes) -> str:
        self.files[SITE / relative] = data
        return relative

    def own(self, relative: str) -> None:
        self.owned_dirs.append(SITE / relative)

    def stale(self) -> list[str]:
        changed = [p for p, data in self.files.items() if not p.is_file() or p.read_bytes() != data]
        extra = [p for d in self.owned_dirs if d.is_dir() for p in d.rglob('*') if p.is_file() and p not in self.files]
        return sorted(str(p.relative_to(SITE)) for p in changed + extra)

    def write(self) -> None:
        for directory in self.owned_dirs:
            for path in directory.rglob('*') if directory.is_dir() else []:
                if path.is_file() and path not in self.files:
                    path.unlink()
        for path, data in self.files.items():
            if not path.is_file() or path.read_bytes() != data:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)


# ── characters ──────────────────────────────────────────────────────────────


def selected_asset(record: dict, kind: str, role: str) -> dict | None:
    return next((a for a in record['assets']['assets'] if a['kind'] == kind and a.get('role') == role), None)


def kit_status(record: dict) -> str:
    selected = [v['id'] for v in record['variants']['records'] if v['status'] == 'selected']
    return 'hypothesis' if HYPOTHESIS_VARIANT in selected else 'authored'


def unquote(text: str | None) -> str | None:
    return text.strip().strip('“”"').strip() if text else None


def summary(record: dict, media: dict[str, str]) -> dict:
    dossier = record.get('dossier') or {}
    lore = dossier.get('lore') or {}
    return {
        'id': record['id'],
        'name': record['name'],
        'code': record['code'],
        'role': record['role'],
        'rarity': record['rarity'],
        'callsign': record['callsign'],
        'signal': record['signal'],
        'pronouns': record.get('pronouns'),
        'kit': kit_status(record),
        'identity': dossier.get('identity'),
        'weapon': dossier.get('weaponConcept'),
        'quote': unquote(lore.get('combatQuote')),
        'stats': {key: record[key] for key in ('hp', 'armor', 'stability', 'moveSpeed')},
        'skills': [{'slot': slot, 'name': record[slot]['name'], 'icon': media.get(slot)} for slot in SLOTS],
        'pending': dossier.get('pending') or [],
        'media': {key: media[key] for key in ARTWORK if key in media},
    }


class ImageCache:
    """Re-encode an image only when its source bytes change."""

    def __init__(self, outputs: Outputs, check: bool, manifest: str = 'characters/media/manifest.json') -> None:
        self.outputs, self.check, self.path = outputs, check, manifest
        path = SITE / manifest
        self.previous = json.loads(path.read_text()) if path.is_file() else {}
        self.manifest: dict[str, str] = {}

    def webp(self, source: Path, relative: str, box: tuple[int, int], quality: int, blur: int = 0) -> str:
        data = source.read_bytes()
        recipe = f'webp q{quality} m{WEBP_METHOD} {box[0]}x{box[1]} alpha>={ALPHA_FLOOR}' + (f' blur{blur}' if blur else '')
        digest, target = f'{content_digest(data)} {recipe}', SITE / relative
        self.manifest[relative] = digest
        if self.previous.get(relative) == digest and target.is_file():
            return self.outputs.put(relative, target.read_bytes())
        if self.check:
            return self.outputs.put(relative, b'')  # stale: the manifest names a different source
        if lfs_pointer(data):
            sys.exit(f'{source} changed and is a git lfs pointer: run `git lfs pull` in its checkout')
        from PIL import Image, ImageFilter  # noqa: PLC0415  (only an image change needs Pillow)

        image = Image.open(io.BytesIO(data))
        image = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
        if image.mode == 'RGBA':
            image.putalpha(image.getchannel('A').point(lambda a: 0 if a < ALPHA_FLOOR else a))
        image.thumbnail(box, Image.Resampling.LANCZOS)
        if blur:
            image = image.filter(ImageFilter.GaussianBlur(blur))
        buffer = io.BytesIO()
        image.save(buffer, 'WEBP', quality=quality, method=WEBP_METHOD)
        return self.outputs.put(relative, buffer.getvalue())

    def finish(self) -> None:
        self.outputs.put(self.path, (json.dumps(self.manifest, indent=1, sort_keys=True) + '\n').encode())


def sync_characters(root: Path, outputs: Outputs, check: bool) -> dict:
    catalog = json.loads((root / 'data/catalog.json').read_text())
    order = json.loads((root / 'fighters/roster.json').read_text())['roster']
    records = {record['id']: record for record in catalog['characters']}
    images = ImageCache(outputs, check)
    for owned in ('characters/media', 'characters/data'):
        outputs.own(owned)

    classes = []
    for record in json.loads((root / 'docs/icon-vectors.json').read_text())['records']:
        if record['slot'] == 'role':
            icon = outputs.put(f"characters/media/classes/{record['role']}.svg", (root / record['path']).read_bytes())
            classes.append({'id': record['role'], 'icon': icon})
    classes.sort(key=lambda c: ROLES.index(c['id']))

    fighters = []
    for fighter_id in order:
        record, base = records[fighter_id], f'characters/media/{fighter_id}'
        media = {}
        for key, ((kind, role), box, quality) in ARTWORK.items():
            asset = selected_asset(record, kind, role)
            if asset:
                media[key] = images.webp(root / asset['path'], f'{base}/{key}.webp', box, quality)
        for slot in SLOTS:
            asset = next((a for a in record['assets']['assets'] if a['kind'] == 'skill-icon' and a['role'] == slot), None)
            if asset and asset['path'].endswith('.svg'):
                media[slot] = outputs.put(f'{base}/skills/{slot}.svg', (root / asset['path']).read_bytes())
        fighters.append(summary(record, media))
        module = json.loads((root / f'fighters/{fighter_id}/canonical.json').read_text())
        outputs.put(f'characters/data/{fighter_id}.json', dumps({
            'record': record,
            'augments': catalog.get('augments', {}).get(fighter_id),
            'module': module,
        }))
    images.finish()

    for role in classes:
        role['count'] = sum(f['role'] == role['id'] for f in fighters)
    outputs.put('characters/data/systems.json', dumps({key: catalog[key] for key in ('units', 'systems', 'equipment')}))
    source = {
        'repository': 'veil-break/characters',
        'version': catalog['version'],
        'commit': commit_of(root),
        'fingerprint': catalog['fingerprint'],
    }
    progression = catalog['systems']['skillPoints']
    outputs.put('data/roster.json', dumps({'source': source, 'progression': progression, 'classes': classes, 'fighters': fighters}))
    return source


# ── design system ───────────────────────────────────────────────────────────


def sync_design_system(root: Path, outputs: Outputs) -> dict:
    gui = root / 'packages/com.veilbreak.gui'
    dist = gui / 'Web~/dist'
    outputs.own('vendor/veilbreak/gui')
    for name in KIT_FILES:
        outputs.put(f'vendor/veilbreak/gui/{name}', (dist / name).read_bytes())
    for font in sorted((dist / 'fonts').iterdir()):
        outputs.put(f'vendor/veilbreak/gui/fonts/{font.name}', font.read_bytes())
    source = {
        'repository': 'veil-break/veilbreak-design-system',
        'package': 'com.veilbreak.gui',
        'version': json.loads((gui / 'package.json').read_text())['version'],
        'web': json.loads((gui / 'Web~/package.json').read_text())['version'],
        'commit': commit_of(root),
    }
    outputs.put('vendor/veilbreak/gui/source.json', (json.dumps(source, indent=1) + '\n').encode())
    return source


# ── arcade ──────────────────────────────────────────────────────────────────


def sync_arcade(root: Path, outputs: Outputs, check: bool) -> dict:
    outputs.own('assets/arcade')
    images = ImageCache(outputs, check, 'assets/arcade/manifest.json')
    (shot_box, shot_quality), (wash_box, wash_quality, wash_blur) = ARCADE_SHOT, ARCADE_WASH
    for scene in ARCADE_SCENES:
        capture = root / ARCADE_SCREENSHOTS / f'{scene}.png'
        images.webp(capture, f'assets/arcade/{scene}.webp', shot_box, shot_quality)
        images.webp(capture, f'assets/arcade/{scene}.wash.webp', wash_box, wash_quality, wash_blur)
    images.finish()
    source = {
        'repository': 'veil-break/.github-private',
        'path': ARCADE_SCREENSHOTS,
        'commit': commit_of(root, ARCADE_SCREENSHOTS),
        'scenes': list(ARCADE_SCENES),
    }
    outputs.put('assets/arcade/source.json', (json.dumps(source, indent=1) + '\n').encode())
    return source


PRODUCERS = ('characters', 'design-system', 'arcade')


def main() -> int:
    workspace = SITE.parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--characters', type=Path, default=first_existing(workspace / 'characters', workspace / 'veilbreak-characters'))
    parser.add_argument('--design-system', type=Path, default=first_existing(workspace / 'veilbreak-design-system'))
    parser.add_argument('--hub', type=Path, default=first_existing(workspace / 'veilbreak-readme', workspace / '.github-private'))
    parser.add_argument('--only', action='append', choices=PRODUCERS, help='sync or check only this producer (repeatable)')
    parser.add_argument('--check', action='store_true', help='write nothing; exit 1 when an output is stale')
    args = parser.parse_args()
    wanted = args.only or PRODUCERS
    roots = {'characters': args.characters, 'design-system': args.design_system, 'arcade': args.hub}
    missing = [name for name in wanted if not roots[name]]
    if missing:
        parser.error(f"no sibling checkout found for {', '.join(missing)}: pass --characters, --design-system or --hub")

    outputs, labels = Outputs(), []
    if 'characters' in wanted:
        characters = sync_characters(roots['characters'].resolve(), outputs, args.check)
        labels.append(f"characters {characters['version']} @ {characters['commit'][:8]}")
    if 'design-system' in wanted:
        kit = sync_design_system(roots['design-system'].resolve(), outputs)
        labels.append(f"gui {kit['version']} @ {kit['commit'][:8]}")
    if 'arcade' in wanted:
        arcade = sync_arcade(roots['arcade'].resolve(), outputs, args.check)
        labels.append(f"arcade screenshots @ {arcade['commit'][:8]}")
    stale = outputs.stale()
    label = ' · '.join(labels)
    if args.check:
        print('\n'.join(f'stale: {path}' for path in stale) or f'up to date ({label})')
        return 1 if stale else 0
    outputs.write()
    print(f'{len(stale)} file(s) updated ({label})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
