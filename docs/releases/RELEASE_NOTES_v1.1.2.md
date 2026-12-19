# Lumi v1.1.2

Lux gets her own face in the web chat while VTube Studio is down.

## New

- **Two-slot fallback avatar.** When VTube Studio is closed, the chat's avatar panel now has
  a slot for each sister. Lux's own Live2D model shows while her VTube Studio (port 8002) is
  closed or reconnecting and she's in the chat (Duo, or Lux has it): beside Lumi, or alone if
  Lumi's VTube Studio is fine. Each slot goes when that sister's VTube Studio connects again.
- **Each mouth moves on her own lines.** Lumi's face still talks for Lux while Lux has no face
  on screen. Poking Lux's model gets Lux's reaction.

## Setup

Point Lux's slot at her model folder in `data/avatars/live2d_lux.json`, the same shape as
Lumi's `live2d.json`:

```json
{ "folder": "C:\\path\\to\\Live2DModels\\Lux" }
```

Without that file her slot never shows. See [docs/lux.md](../lux.md).

## Fixes

- A second Live2D model drew nothing: the Live2D plugin's shaders only work on the first
  canvas. Both sisters now draw on one shared canvas, which also resizes with the panel.

## For developers

`/api/status` adds `chat_mode` and `vts_lux`; Lux's frames are `avatar_frame_lux`; the
avatar socket events carry `who` (no `who` means Lumi). Details in [CHANGELOG.md](../../CHANGELOG.md).

Tests: 2684 passed (the known Windows-only `test_safe_path_rejects_absolute_outside_root`
deselected).
