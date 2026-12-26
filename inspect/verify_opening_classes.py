"""Read-only inventory of complete Window and Door SVG class attributes.

Scans model.svg in the first 30 numeric plan folders. It does not modify data.
"""

from collections import Counter, defaultdict
import os
from pathlib import Path
import xml.etree.ElementTree as ET


DATASET = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
PLAN_LIMIT = 30
SHAPE_TAGS = {"polygon", "path"}


def local_name(tag):
    """Remove an XML namespace, if present."""
    return tag.rsplit("}", 1)[-1]


def element_kind(tag):
    name = local_name(tag)
    if name == "g":
        return "group"
    if name in SHAPE_TAGS:
        return name
    return "other"


def main():
    plan_dirs = sorted(
        (path for path in DATASET.iterdir() if path.is_dir() and path.name.isdigit()),
        key=lambda path: int(path.name),
    )[:PLAN_LIMIT]

    inventory = {
        "Window": defaultdict(lambda: {"elements": 0, "plans": set(), "tags": Counter(), "kinds": Counter()}),
        "Door": defaultdict(lambda: {"elements": 0, "plans": set(), "tags": Counter(), "kinds": Counter()}),
    }
    matching_elements = defaultdict(list)

    for plan_dir in plan_dirs:
        svg_path = plan_dir / "model.svg"
        if not svg_path.is_file():
            print(f"SKIP {plan_dir.name}: model.svg not found")
            continue
        root = ET.parse(svg_path).getroot()
        for element in root.iter():
            # Keep the complete stored attribute as the inventory key. No splitting.
            class_value = element.attrib.get("class", "")
            for category in inventory:
                if category not in class_value:
                    continue
                item = inventory[category][class_value]
                item["elements"] += 1
                item["plans"].add(plan_dir.name)
                tag = local_name(element.tag)
                kind = element_kind(element.tag)
                item["tags"][tag] += 1
                item["kinds"][kind] += 1
                matching_elements[(category, class_value)].append((plan_dir.name, element))

    print(f"Dataset: {DATASET}")
    print(f"Numeric plans selected: {len(plan_dirs)} ({', '.join(path.name for path in plan_dirs)})")
    for category, classes in inventory.items():
        print(f"\n{category} COMPLETE CLASS INVENTORY")
        if not classes:
            print("  (none)")
        for class_value in sorted(classes):
            item = classes[class_value]
            tags = ", ".join(f"{tag}={count}" for tag, count in sorted(item["tags"].items()))
            kinds = ", ".join(f"{kind}={count}" for kind, count in sorted(item["kinds"].items()))
            plans = ", ".join(sorted(item["plans"], key=int))
            print(f"  class={class_value!r}")
            print(f"    elements={item['elements']}; plans={len(item['plans'])}: {plans}")
            print(f"    XML tags: {tags}")
            print(f"    element kinds: {kinds}")

    print("\nDOOR CONTAINER / NESTING CHECK")
    for class_value in sorted(inventory["Door"]):
        if class_value == "Doors" or class_value.startswith("Door "):
            item = inventory["Door"][class_value]
            print(f"  {class_value!r}: {item['elements']} matching elements in {len(item['plans'])} plans")
    nested = Counter()
    for (category, class_value), records in matching_elements.items():
        if category != "Door" or class_value != "Doors":
            continue
        for _, element in records:
            for child in element.iter():
                child_class = child.attrib.get("class", "")
                if child is not element and child_class.startswith("Door "):
                    nested[(child_class, local_name(child.tag))] += 1
    if nested:
        for (class_value, tag), count in sorted(nested.items()):
            print(f"  nested under a Doors container: class={class_value!r}, tag={tag}, elements={count}")
    else:
        print("  No Door-prefixed class elements nested directly or indirectly under a class='Doors' element.")

    print("\nWINDOW ANNOTATION / GEOMETRY CHECK")
    for class_value in sorted(inventory["Window"]):
        item = inventory["Window"][class_value]
        print(f"  {class_value!r}: group elements={item['kinds']['group']}; polygon elements={item['kinds']['polygon']}; path elements={item['kinds']['path']}; other={item['kinds']['other']}")

    print("\nNESTED GEOMETRY TAGS WITHIN ANNOTATION GROUPS")
    for category in ("Window", "Door"):
        print(f"  {category}:")
        for class_value in sorted(inventory[category]):
            descendants = Counter()
            for _, element in matching_elements.get((category, class_value), []):
                descendants.update(local_name(child.tag) for child in list(element.iter())[1:])
            detail = ", ".join(f"{tag}={count}" for tag, count in sorted(descendants.items())) or "(no nested elements)"
            print(f"    {class_value!r}: {detail}")


if __name__ == "__main__":
    main()
