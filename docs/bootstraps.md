# Bootstraps

The parts of an application are generated, not typed by hand: the domain
`ingots` of [ak-py-bootstrap](https://ak-py-bootstrap.readthedocs.io/en/stable/)
holds a bootstrap for each part, which writes its module and a test of it.
They come with the package, so the tool needs `ingots` next to it:

```bash
uvx --from ak-py-bootstrap --with ingots bootstrap list
uvx --from ak-py-bootstrap --with ingots bootstrap describe ingots/entity
uvx --from ak-py-bootstrap --with ingots bootstrap build ingots/entity \
    --name order-book --parent ingot_shop.orders
```

In a package with `ak-py-bootstrap` among its dev dependencies it is
`uv run bootstrap ...`. `describe` before `build`; the files go under
`--dest` (the current directory), the root of the repository.

## What a bootstrap does

- It adds **one thing** to a project that exists, but for `ingots/project`
  and `ingots/addon`, which start one: a class and a test of it.
  It does not wire the thing into a project, the slot of your project is
  not guessed. The test declares a tiny project of its own with the thing
  in its slot, so the result is tested at once.
- The templates are plain: nothing counts the length of a line, so a long
  name can make a line longer than 88 columns. Run `black` on the result.
- No instruction files and no `TODO` are left in the result. What is left
  to you, the slot to put it in, the flags to bind, is told by `build`
  after the files are written, under `next steps` with the names filled in,
  and by `describe` before, with the placeholders as they are in the
  template, so read it there.

## Parameters

| Parameter | Meaning |
| --- | --- |
| `--name` | the name of the thing, kebab or snake case; the class and the module names come from it (`order-book`: `OrderBook`, `order_book.py`) |
| `--parent` | the dotted package the module goes into, as `ingot_shop.orders`; **required** by every bootstrap but `addon`, `project` and `test-case` |
| `--project` | `test-case` only: the dotted path of the project class, `shop.project.ShopProject` |

The test goes to `tests/`, mirroring the package without its root:
`ingot_shop.orders` is `tests/orders/`. For `test-case` `--parent` is the
package its tests mirror, not a place of a module, and it may be empty
(`tests/`). For `project` it may be empty too, the root, and then the name
may be empty as well: a flat application.

## The parts

| Bootstrap | Writes |
| --- | --- |
| `ingots/addon` | the repository of a new addon of `ak-ingots`: `Makefile`, `pyproject.toml`, the workflows, the changelog, `README.md`, and the project of `ingots/project` in it |
| `ingots/project` | a project, its settings and logging units, `__main__.py` and a test; with no name, a flat application; `--class-prefix OTel` names its classes |
| `ingots/unit` | a package with a unit, the domain of a part, and a test |
| `ingots/entity` | an entity, `<Name>(Entity)`, and a test |
| `ingots/component` | a component with `SHUTDOWN_ORDER`, `_configure` and `_shut_down` |
| `ingots/operation` | an operation, its `<Name>Parameters` beside it, `_get_permissions` and a test that runs it as root |
| `ingots/permission-flags` | `<Name>Flags`, the flags of a unit, in its `permissions` module |
| `ingots/command` | a command, its group of the command line `<Name>CommandsUnit` and a test |
| `ingots/test-case` | the test case of a project, on a `ProjectFixture` |

## Recipes

What is not a bootstrap, because it is one file whose content only you know.

**An operation of a new unit.** Three builds into one directory; the files
that exist are kept:

```bash
bootstrap build --skip-existing ingots/unit --name shop --parent ingot_shop
bootstrap build --skip-existing ingots/permission-flags --name shop --parent ingot_shop.shop
bootstrap build --skip-existing ingots/operation --name place-order --parent ingot_shop.shop
```

**An operation of a unit that exists.** `ingots/operation` alone, and what
its next steps say.

**A policy.** An operation of a group of the unit that owns it, which refuses
by raising. The group fixes its parameters, so build an `operation` and
replace its `Parameters` with the group's; a test of it needs the parameters
of the group, which only you can build.

**A strategy.** An entity whose hook has a working default, in a slot; the
application replaces it by a subclass. Build an `entity`, write the hook with
its default and put the entity in the slot of the unit.
