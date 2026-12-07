"""aikido_targets.py: the Aikido reply targets of a /fix run, one per comment. Owner of the `<path>:<line>=<comment id>`
spec and of the dedupe of targets by comment id. Import it; never parse the spec another way."""
import script_utils


class AikidoSpecError(ValueError):
    """An Aikido spec or target list that cannot be used: the message says why. Each caller converts it to its own
    error."""


def parse_aikido(spec):
    """The target {path, line, comment_id} of a `<path>:<line>=<numeric comment id>` spec."""
    target, separator, comment_id = spec.rpartition("=")
    path, line = script_utils.split_location(target)
    if not separator or not path or not line or not comment_id.strip().isdigit():
        raise AikidoSpecError(f"--aikido {spec!r} is not <path>:<line>=<numeric comment id>")
    return {"path": path, "line": line, "comment_id": comment_id.strip()}


def spec_of(target):
    """The `<path>:<line>=<comment id>` spec of a target; `parse_aikido` reads it back."""
    return f"{target['path']}:{target['line']}={target['comment_id']}"


def parse_targets(specs):
    """The unique targets of the specs, in first-seen order. Raises AikidoSpecError for a bad spec or a comment id with
    two locations."""
    return unique_targets([parse_aikido(spec) for spec in specs])


def unique_targets(targets):
    """The targets with each comment_id once, in first-seen order. One comment_id with two locations raises."""
    first_seen = {}
    for target in targets:
        comment_id = target["comment_id"]
        earlier = first_seen.get(comment_id)
        if earlier is None:
            first_seen[comment_id] = target
            continue
        if (earlier["path"], earlier["line"]) != (target["path"], target["line"]):
            raise AikidoSpecError(
                f"Aikido comment id {comment_id} has two locations: "
                f"{earlier['path']}:{earlier['line']} and {target['path']}:{target['line']}")
    return list(first_seen.values())
