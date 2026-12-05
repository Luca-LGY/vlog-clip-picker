# Manifest Schema for `vlog_picker.py build`

Pass this JSON file to `uv run scripts/vlog_picker.py build --manifest <manifest.json> --output-dir <out_dir>`.

## Top-Level Fields

| Field | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `title` | string | Yes | Page title displayed at top of `打开审片挑选器.html` (also scopes `localStorage` state). |
| `subtitle` | string | No | Brief Chinese/English guidance shown under the title. |
| `lut` | string | No | Absolute path to a `.cube` LUT file (can also be overridden via `--lut`). |
| `bgm` | string | No | Absolute path to a BGM audio file (`.wav`, `.mp3`, `.flac`, `.m4a`). Automatically looped/trimmed and ducked around `voice: true` shots in the mainline preview reel. |
| `mainline` | array | Yes | Ordered list of proposed mainline shots (`#01`..`#NN`). |
| `candidate_groups` | array | No | One or more curated pools of alternate/bonus clips for the user to audition and add/swap. |

## Mainline Shot Object (`mainline[]`)

| Field | Type | Required | Default | Description |
| :--- | :--- | :---: | :---: | :--- |
| `src` | string | Yes | — | Absolute path to source video file. |
| `start` | number | Yes | `0.0` | In-point in source video (seconds). |
| `duration` | number | Yes | — | Timeline duration of this shot in seconds (after speed adjustment). |
| `desc` | string | Yes | filename | Concise Chinese/English shot label burned into top-left corner and card title. |
| `chapter` | string | No | `""` | Storyline chapter badge (e.g., `"启程"`, `"漂流"`, `"登顶天池"`, `"归途"`). |
| `speed` | number | No | `1.0` | Playback speed (`0.5`..`2.0`). Source window read is `duration * speed`. Always keep `1.0` for `voice: true` shots! |
| `voice` | boolean | No | `false` | If `true`, keeps live speech boosted and smoothly ducks BGM `-10 dB` during this shot. |
| `ambient` | boolean | No | `false` | If `true` (and `voice: false`), keeps subtle ambient audio (`-10 dB`) like waterfall/plane engine. |
| `mute` | boolean | No | auto | Explicitly mute (`true`) or keep (`false`). Defaults to muted unless `voice` or `ambient` is `true`. |
| `gain_db` | number | No | auto | Audio gain in dB (defaults to `+4` for voice, `-10` for ambient, `0` otherwise). |
| `flagged` | boolean | No | `false` | Highlights card with an amber/red border and `"建议重点看"` badge if the agent wants extra user confirmation on framing/expression. |

## Candidate Group Object (`candidate_groups[]`)

| Field | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `title` | string | Yes | Section heading (e.g. `"精选人像与互动备选"` or `"天池正脸替换候选"`). Each group gets its own stitched compilation MP4 in addition to individual playable cards. |
| `items` | array | Yes | List of candidate clips (`code`, `src`, `start`, `duration`, `desc`, optional `tag`, `recommended`, `voice`, `speed`, `mute`, `gain_db`). |

### Candidate Item Object (`candidate_groups[].items[]`)

- `code` (string, required): Short unique selectable ID like `"P01"`, `"A1"`, `"3A"`. Must be unique across all candidate groups!
- `src`, `start`, `duration`, `desc`: Same as mainline shots.
- `recommended` (boolean, optional): Marks the tag green to highlight the agent's top pick.
- `tag` (string, optional): Short badge text (e.g., `"首选推荐"`, `"双人互动"`, `"风景备选"`).

## Minimal Example

```json
{
  "title": "长白山旅行 Vlog · 主线与精选素材挑选器",
  "subtitle": "已按行程顺序排好 2 分钟主线，并另外挑了 12 段高颜值备选。直接点播视频勾选，点右下角一键复制发给我。",
  "lut": "/path/to/D-Log_M_to_Rec709.cube",
  "bgm": "/path/to/bgm.wav",
  "mainline": [
    {
      "src": "/Volumes/ExternalDrive/raw_footage/DJI_0004.MP4",
      "start": 0.5,
      "duration": 3.5,
      "chapter": "启程",
      "desc": "凌晨出发夜路",
      "ambient": true
    },
    {
      "src": "/Volumes/ExternalDrive/raw_footage/DJI_0006.MP4",
      "start": 10.5,
      "duration": 5.5,
      "chapter": "启程",
      "desc": "车内对话与导航",
      "voice": true,
      "gain_db": 4
    }
  ],
  "candidate_groups": [
    {
      "title": "精选人像与互动备选 (P01-P06)",
      "items": [
        {
          "code": "P01",
          "src": "/Volumes/ExternalDrive/raw_footage/DJI_0081.MP4",
          "start": 0.5,
          "duration": 4.0,
          "desc": "阳光白桦林三人比耶",
          "tag": "首选推荐",
          "recommended": true
        }
      ]
    }
  ]
}
```
