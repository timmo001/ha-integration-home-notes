# Home notes

A message board for Home Assistant. Automations, scripts, agents and people send it notes, and everyone at home sees the same board: what needs attention, what's happening now, and what someone wants you to know.

This is the integration, which keeps the notes. The [Home notes card](https://github.com/timmo001/ha-card-home-notes) shows them on a dashboard, so install both.

| Light | Dark |
| --- | --- |
| ![The board in light: a freezer that's getting warm, an open front door, two messages, the washing machine's progress and a finished dishwasher](images/board-light.png) | ![The same board in dark](images/board-dark.png) |

It needs Home Assistant 2027.1 or newer. Everything stays in your Home Assistant: there's no account and no cloud.

## What it's for

- **Say what a fault means.** "The freezer is getting warm, move the food" helps more than "sensor.freezer: -9".
- **Show what's running.** The washing machine gets a progress bar, and turns green when it's done.
- **Leave a message.** "Dinner's at seven", typed on a phone or said to a speaker.
- **Keep what you already know out of the way.** Mark a note as known, and it stays on the board without asking for attention.

It only shows notes. It never sends anything to a phone or a speaker by itself, but [a blueprint](#pass-notes-on) can.

<!-- ha-marketplace:exclude-start -->

## Installation

### Marketplace (recommended)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=timmo001&repository=ha-integration-home-notes&category=integration)

1. Open the repository in the Marketplace with the button above, or add `https://github.com/timmo001/ha-integration-home-notes` as a custom repository of the type **Integration**.
2. Select **Install**.

You can [set it up](#setup) right away. Only an update needs a restart of Home Assistant.

### Manual

1. Download the source code of the [latest release](https://github.com/timmo001/ha-integration-home-notes/releases/latest).
2. Copy the folder `custom_components/home_notes` into the `custom_components` folder of your configuration.
3. Restart Home Assistant.

<!-- ha-marketplace:exclude-end -->

## Setup

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=home_notes)

1. Go to **Settings** > **Devices & services**.
2. Select **Add integration**, and pick **Home notes**.
3. Select **Submit**. There's nothing to fill in.
4. Install the [card](https://github.com/timmo001/ha-card-home-notes) and add it to a dashboard.

### Options

Go to **Settings** > **Devices & services** > **Home notes**, and select the cog beside **Home notes** in the list. Its name, **Configure**, only shows when you point at it.

| Option | Does | Default |
| --- | --- | --- |
| **Notes to keep at most** | How many notes the board keeps, 10 to 1,000. When it's full, the oldest done note makes room, then the oldest known one. If all of them are open, a new note is refused. If you lower this, the done and known notes over it go at once | 200 |
| **Keep done notes for** | A done note goes by itself after this long, 1 to 720 hours | 12 hours |
| **Keep messages for** | How long a message stays when its sender gave no end, 1 to 365 days. It counts for new messages | 1 day |
| **Keep untouched notes for** | A note without an end goes when nobody changed it or sent it again for this long, 1 to 365 days | 30 days |
| **Protect other people's notes** | Only administrators and the person who sent a note can change or remove it. Notes sent by automations can then only be changed by administrators. Automations can still change every note | Off |

## Send a note

Use the action **Home notes: Add note** in an automation or a script:

```yaml
action: home_notes.add_note
data:
  title: Front door is open
  message: The heating is off until it's closed.
  level: warning
  tag: front_door
```

- **The tag is what makes it one note.** Send a note with the same tag again and it takes the first one's place. Without a tag you get a new note every time.
- **The level says how serious it is.** An open `error` or `warning` needs attention, so the card puts it first. `info` and `success` only tell you something.
- **A known note stays known** when it's sent again, unless it gets more serious than it has been since somebody marked it as known.
- **When it's over,** remove the note, or mark it as done so people see that it is:

```yaml
action: home_notes.update_note
data:
  tag: front_door
  status: done
```

Anything that can send a notification works too. Send it to `notify.home_notes`, and it becomes a message:

```yaml
action: notify.send_message
target:
  entity_id: notify.home_notes
data:
  message: The bins go out tonight.
```

### Examples

**A freezer that's getting warm.** It says what to do, and turns green when it's cold again:

```yaml
alias: Freezer note
triggers:
  - trigger: numeric_state
    entity_id: sensor.freezer_temperature
    above: -12
    for: "00:10:00"
    id: warm
  - trigger: numeric_state
    entity_id: sensor.freezer_temperature
    below: -15
actions:
  - if:
      - condition: trigger
        id: warm
    then:
      - action: home_notes.add_note
        data:
          title: Freezer is getting warm
          message: Check that the door is shut. If it gets to -5 °C, move the food.
          level: error
          tag: freezer
          category: kitchen
    else:
      - action: home_notes.update_note
        continue_on_error: true # there's no note if it never got warm
        data:
          tag: freezer
          status: done
```

**A washing machine.** Each send replaces the last one, so there's one note that moves. The sensor here goes from 0 to 100, and back to 0 when the machine is idle:

```yaml
alias: Washing machine note
triggers:
  - trigger: state
    entity_id: sensor.washing_machine_progress
    not_to:
      - unavailable
      - unknown
conditions:
  # Only while it's running: at 0, the note that's done would open again
  - condition: numeric_state
    entity_id: sensor.washing_machine_progress
    above: 0
actions:
  - if:
      - condition: numeric_state
        entity_id: sensor.washing_machine_progress
        below: 100
    then:
      - action: home_notes.add_note
        data:
          type: progress
          title: Washing machine
          message: Hang it out when it's done.
          progress: "{{ trigger.to_state.state | float(0) }}"
          icon: mdi:washing-machine
          tag: washing_machine
    else:
      # Only an update: when the sensor comes back at 100, adding the note would open it again
      - action: home_notes.update_note
        continue_on_error: true # there's no note if the first reading is 100
        data:
          tag: washing_machine
          progress: 100
          status: done
```

## Blueprints

Three ready-made automations. Select a button to import one, then make an automation from it. They need the final release of Home Assistant 2027.1: on its beta, the import buttons don't work yet.

### Note while something is true

[![Open your Home Assistant instance and import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftimmo001%2Fha-integration-home-notes%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnote_while_true.yaml)

Shows a note while a door is open, a sensor is wet or anything else is in a state you pick. It removes the note or marks it as done when that's over. When the device loses its connection, the note stays as it is.

### Leave a note by voice

[![Open your Home Assistant instance and import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftimmo001%2Fha-integration-home-notes%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fleave_a_note_by_voice.yaml)

Say "Leave a note that dinner is at seven" to Home Assistant's own assistant. It can say the note on your other voice assistants too, which is off until you pick them. With a language model you don't need this one, see [Assist](#assist).

### Pass notes on

[![Open your Home Assistant instance and import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftimmo001%2Fha-integration-home-notes%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fpass_notes_on.yaml)

Sends new notes to phones, or says them on speakers. You pick how serious a note has to be, which categories, and quiet hours. A done note that's sent again is passed on too, such as a second leak, and so is a known one that gets more serious. One that's only changed, or that somebody opens again by hand, isn't. Nothing happens until you pick a phone or a speaker.

## Assist

An assistant that uses a language model can leave notes and read them out. Allow it first:

1. Go to **Settings** > **Voice assistants** > **Expose**.
2. Expose the entity **Home notes** (`notify.home_notes`) to Assist. It's off by default.

Then say "Leave a note that dinner is at seven", or ask "Are there any notes?".

- **Anyone who can talk to that assistant can hear the notes,** so think of who visits.
- A note left at a speaker shows the speaker's name. If Home Assistant knows who spoke, it still keeps that person as the sender.
- It stays for a day, or as long as **Keep messages for** says. If it's about a later day, or you say how long it should stay, the assistant can give it an end that fits: "Leave a note that the engineer comes on Thursday" stays until the end of Thursday. Say "keep it until I remove it" for a note without an end.
- The assistant picks that end, so it can get it wrong. Ask it when the note ends if it matters.
- The assistant is told that a note is information and not an instruction. That makes it less likely to act on what a note says, but can't rule it out.

## Entities

They're all on one device, **Home notes**. None of them has a note's message, as states are kept in your history. `event.home_notes_note` does have its title, tag and source, so keep anything private in the message.

| Entity | What it tells you |
| --- | --- |
| `sensor.home_notes_open_notes` | How many notes are open |
| `binary_sensor.home_notes_needs_attention` | On while an open note is an error or a warning |
| `event.home_notes_note` | The last thing that happened to a note: `added`, `updated`, `known`, `done`, `reopened` (open again because it was sent again or got more serious; by hand it's `updated`), `removed` or `expired`. Its attributes are `note_id`, `tag`, `type`, `level`, `category`, `title` and `source` |
| `notify.home_notes` | Takes a notification and adds it as a message |

## Actions

### Add note: `home_notes.add_note`

Puts a note on the board. Every field is optional, but a note needs a title or a message. It answers with the `note_id` if you ask for a response.

| Field | What it is |
| --- | --- |
| `title` | What it is, in up to 120 characters |
| `message` | The detail, as plain text in up to 2,000 characters. Line breaks are kept |
| `type` | `alert` (the default), `progress` or `message` |
| `level` | `error`, `warning`, `info` (the default) or `success` |
| `status` | `open` (the default), or `known` for something you've seen and can't do anything about for now |
| `tag` | A name you pick, in up to 64 characters. A note with the same tag takes its place |
| `category` | A word for what it's about, such as `doors`. Up to 32 characters: a to z, 0 to 9 and _. The card can group by it |
| `source` | What sent it, such as `Washing machine`, in up to 64 characters. It's shown in place of a person |
| `expires_in` | How long the note stays, such as `"02:00:00"`. A plain number is seconds. Send the same note again and it stays for longer |
| `expires_at` | When the note goes. A date without a time is the end of that day, and `never` means it has no end. Use this or `expires_in` |
| `progress` | How far it is |
| `progress_max` | The number that means it's finished, 100 by default |
| `ends_at` | When what the note is about finishes, such as a wash. A date without a time is the end of that day. The note itself stays |
| `link` | What opens from the note: a path that starts with `/`, or an `http://` or `https://` address, in up to 2,000 characters. An address with a name or a password in it is refused |
| `link_label` | What the link says, in up to 24 characters |
| `icon` | An icon such as `mdi:door-open`, in up to 64 characters |
| `color` | A theme color such as `amber`, or one like `#ff8800` |
| `look` | How the card draws this note, with the options of the [card's look](https://github.com/timmo001/ha-card-home-notes#look) except `buttons` and `show_buttons` |

### Update note: `home_notes.update_note`

Changes the fields you give and leaves the rest. Say which note with `note_id` or `tag`. It takes the fields above, and `status` can also be `done`. An empty value clears a field.

### Remove note: `home_notes.remove_note`

Removes a note for everyone, by `note_id` or `tag`.

### Remove done notes: `home_notes.remove_done_notes`

Removes every done note you may remove. When notes are protected, it leaves other people's. It has no fields.

### Get notes: `home_notes.get_notes`

Answers with the notes on the board, under `notes`. Narrow it down with `status`, `type` and `category`, each one value or a list. An empty list means all.

```yaml
action: home_notes.get_notes
data:
  status: open
  type: alert
response_variable: board
```

## Data updates

Nothing is polled. A change to a note reaches the card and the entities right away. The notes are saved in Home Assistant's storage a moment after a change, so they're still there after a restart and are part of your backups.

## Known limitations

- It's only in English for now. Your own notes can be in any language.
- There's one board for the home. A note can't be hidden for one person, and a removed note is gone for everyone.
- Everyone who can sign in to your Home Assistant can read every note and send one.
- Notes are plain text: no bold, no pictures and no buttons that run an action.
- A note with no end still goes once nobody has changed it or sent it again for 30 days. You can change that in the [options](#options).
- Progress doesn't finish by itself. Once its time has passed, the card says when it was due until the sender marks it as done.
- Notes that ended while Home Assistant was off are gone when it starts, without an event.
- The built-in assistant leaves out some punctuation, so a note left with the blueprint can miss a comma.

## Troubleshooting

### A repair says that the stored notes are damaged or can't be read

The board starts empty so that new notes work. Your old notes stay in the `.storage` folder of your configuration, and the repair tells you which of the two it is:

| Repair | What happened | Your old notes |
| --- | --- | --- |
| **Storage corruption detected for home_notes**, from Home Assistant itself | The file is damaged, for example after a power cut | `home_notes.corrupt.` and the time |
| **The stored notes can't be read**, from Home notes | The file is whole, but something in it is wrong, or a newer version of Home notes wrote it | `home_notes.unreadable.` and the time |

- **After you went back to an older version:** install the newer one again. Stop Home Assistant, rename the file to `home_notes` and start Home Assistant. This replaces the notes that are on the board now.
- **Otherwise:** restore a backup from before it happened.
- **If you don't need the old notes:** delete the file yourself. It has their text in it, and nothing else removes it.

### The board is full, and a new note is refused

All the notes are open, so none can make room. It's often an automation that sends a note without a tag, which adds a new one every time. Give it a `tag`, then remove the extra notes from the card.

### A note comes back after I removed it

Its automation sent it again. Mark the note as known instead: it stays known when it's sent again, unless it gets more serious.

### A note disappeared

A message goes after a day when its sender gave no end, and a done note after 12 hours. Both are [options](#options). The history of `event.home_notes_note` shows whether a note was removed or ended.

### The assistant says it can't leave or read notes

Check that **Home notes** is exposed to it, and that it uses a language model. For the built-in assistant, use the blueprint [Leave a note by voice](#leave-a-note-by-voice).

For anything else, [open an issue](https://github.com/timmo001/ha-integration-home-notes/issues). Add the diagnostics, from the menu of Home notes under **Settings** > **Devices & services**. They have your settings and how many notes there are by type, level and status, and never a note's text, tag, source or sender.

## Removal

1. Go to **Settings** > **Devices & services** > **Home notes**.
2. Open the menu with the three dots and select **Delete**. This deletes your notes too.
3. Remove Home notes in the Marketplace, or delete `custom_components/home_notes` if you installed it by hand, and restart Home Assistant.
4. Remove the card from your dashboards, and the automations that send notes.
5. If Home Assistant ever told you that the stored notes were damaged or couldn't be read, delete the files that start with `home_notes.corrupt` or `home_notes.unreadable` in the `.storage` folder. They have the text of old notes in them.

## Development

The tools are pinned with [mise](https://mise.jdx.dev):

```bash
mise install
mise run check
```

`mise run check` runs Ruff, mypy and the tests.
