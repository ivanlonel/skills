# qgis-plugin-ui

An [Agent Skills](https://agentskills.io/specification) skill that makes AI
agents build, change, and review the user interface of a QGIS plugin, so that
it looks and behaves like a part of QGIS. It is for plugins for QGIS 4.4 or
later. Agents get rules, a checker, and an example.

Agents do not load this file. It is for people.

## Layout

| Path | Content |
|---|---|
| `SKILL.md` | Workflow, hard rules, rules for text and behavior. Agents load it when the skill fires. |
| `references/forms.md` | `.ui` files for Qt Designer, and the classes that load them |
| `references/windows.md` | Dialogs, docks, lists, tables, errors at the fields |
| `references/plugin-wiring.md` | Commands, menus, toolbars, docks, and `unload()` |
| `references/settings-pages.md` | Pages in Options, Project Properties, and Layer Properties |
| `references/background-work.md` | Tasks, progress, Cancel, and messages |
| `references/map-tools.md` | Tools that click or draw on the map |
| `references/attribute-forms.md` | The form that QGIS builds for a layer |
| `references/processing-dialogs.md` | Names, order, help, and checks of Processing algorithms |
| `scripts/check_ui.py` | `lint` checks forms. Python 3.9+, standard library only. `render` takes a picture of each window in each theme. Python of QGIS 4.4+. |
| `assets/example/` | A small dialog that follows the rules |

Run the checker's self-test with `python3 scripts/check_ui.py --self-test`.
With QGIS's Python, it also tests `render`.

## Hard rules

These apply in every repository and override repository conventions:

- Each form loads in QGIS and opens in Qt Designer.
- Object names are unique in a form and hide no Qt method. The names that
  QGIS stores start with the plugin's name.
- `unload()` removes everything that the plugin added to QGIS.
- Only the main thread touches widgets, and QGIS stays responsive.
- The user's data is safe: a question before an action that cannot be undone,
  and no lost input after an error.
- Text is readable and complete in each QGIS theme.
- Esc and the close button do the same as Cancel. The keyboard reaches each
  control.

## Where the skill departs from the HIG

The skill follows the QGIS Human Interface Guidelines (HIG), except here:

| HIG | Skill | Reason |
|---|---|---|
| Tab icons at 22×22 | No icon size | No tab widget in the forms of QGIS 4.4.1 sets 22 px |
| No dialog over 580×1000 | A limit for the opening size and the minimum size only | 48 of 178 dialog forms in QGIS are larger. Users resize windows |
| Title case | Only for English | It is an English convention |
| Title case for items in a tree | Sentence case for the names of Processing algorithms, groups, and parameters | In QGIS 4.4.1, 364 of 419 algorithm names have sentence case, and 8 have title case |
| No group box with one item | Two exceptions: a checkable group, and a QGIS widget with several controls | A checkable group needs the box |
| Avoid widget stacks | Two uses: the pages behind a side list, and options that change with a choice above them | QGIS's own properties windows use them behind a side list |

## Sources

The skill combines and reorganizes rules from these sources. Where they
conflict, the skill follows decisions made by its author.

| Source | License | Use |
|---|---|---|
| [QGIS Human Interface Guidelines](https://docs.qgis.org/latest/en/docs/developers_guide/hig.html) | GNU FDL 1.3 or later | Rules in our own words, no copied text |
| [`pyqt6-ui-designer`](https://github.com/aminechraibi/pyqt6-ui-designer) by aminechraibi | None | Ideas only |
| [`pyside6-ui-engineer`](https://github.com/ComeOnOliver/skillshub/blob/main/skills/vosslab/vosslab-skills/pyside6-ui-engineer/SKILL.md), a copy from [`vosslab-skills`](https://github.com/vosslab/vosslab-skills) | MIT | Rules |
| [`qt-ui-design`](https://github.com/TheQtCompanyRnD/agent-skills/blob/main/skills/qt-ui-design/SKILL.md) by The Qt Company | BSD-3-Clause or commercial | Rules |
| [`pyqgis-skills`](https://github.com/GispoCoding/pyqgis-skills) by Gispo | MIT | Earlier work with a load check and a picture script. The checker here is new |

## License

MIT
