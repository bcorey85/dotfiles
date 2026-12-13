"""Docker and Podman container-command unwrapping and env-var extraction for lib/launched_command.py."""

from typing import NamedTuple

import command_words

# docker, podman and docker compose options that take the next word as their value.
# `--opt=value` is one word, read as a flag.
DOCKER_VALUE_OPTIONS = command_words.word_set(
    "-e --env -w --workdir -u --user --entrypoint -v --volume --name -p --publish --network --env-file "
    "-f --file --project-name --project-directory --profile -l --label --mount --add-host --cap-add --cap-drop "
    "--hostname --platform --context --volumes-from -m --memory --cpus --gpus --shm-size --ulimit --tmpfs "
    "--device --restart --pull --security-opt --log-opt --index --ansi --progress --log-driver --cidfile "
    "--ipc --pid --cgroupns --systemd --stop-signal --detach-keys --net --pod --userns --uts --cgroup-parent "
    "--dns --dns-search --dns-option --group-add --health-cmd --health-interval --health-retries --health-timeout "
    "--stop-timeout --ip --ip6 --mac-address --label-file --pids-limit --memory-swap --cpu-shares --cpuset-cpus "
    "--blkio-weight --runtime --sysctl --storage-opt --volume-driver --domainname --expose --link --network-alias "
    "--isolation --kernel-memory --oom-score-adj --attach -a -H --host -c --config --log-level --tlscacert "
    "--tlscert --tlskey --connection --url --identity --root --runroot --storage-driver -h --memory-reservation "
    "--cpu-period --cpu-quota --cpuset-mems --device-cgroup-rule --device-read-bps --device-write-bps "
    "--annotation --tz --secret"
)
# Container programs: `exec` and `run` run the command named after them inside a container.
CONTAINER_PROGRAMS = ("docker", "podman")
# Programs whose `exec` and `run` take a service, container or image (`docker` itself, and the compose launcher).
COMPOSE_PROGRAMS = ("docker", "docker-compose")


class ContainerRun(NamedTuple):
    """Where a container run call sits in its words: `run_index` is the index of the `run` word, `image_index` the
    index of the image word, len(words) when the call names none."""

    run_index: int
    image_index: int


def container_subcommand(words, programs, group_words, verbs):
    """(verb_index, target_index) of a docker or podman call whose words start at the program: the index of the verb
    after the global options and an optional group word, and the index of the service, container or image after the
    verb's own options (len(words) when the call names none). None when the program is not in `programs` or the verb
    is not in `verbs`."""
    if not words or words[0] not in programs:
        return None
    index = command_words.skip_options(words, 1, DOCKER_VALUE_OPTIONS, clusters_take_values=True)
    if index < len(words) and words[index] in group_words:
        index = command_words.skip_options(words, index + 1, DOCKER_VALUE_OPTIONS, clusters_take_values=True)
    if index >= len(words) or words[index] not in verbs:
        return None
    target_index = command_words.skip_options(words, index + 1, DOCKER_VALUE_OPTIONS, clusters_take_values=True)
    return index, target_index


def docker_command_start(words):
    # The index in words where the command run inside the container starts, or None when the words are not a docker
    # exec or run call.
    if not words:
        return None

    group_words = ("compose", "container") if words[0] == "docker" else ()
    found = container_subcommand(words, COMPOSE_PROGRAMS, group_words, ("exec", "run"))
    if found is None:
        return None
    # The word after the options is the service, container or image; the rest is the command.
    return min(found[1] + 1, len(words))


def unwrap_docker(words):
    """The command that a `docker compose exec|run`, `docker-compose exec|run`, `docker exec|run` or `docker
    container exec|run` call runs inside its container, as a list of words (empty when it names none). None when the
    words are not such a call. An option that takes a value is skipped with its value; any other option is a flag."""
    command_start = docker_command_start(words)
    if command_start is None:
        return None
    return words[command_start:]


def container_run(words):
    """Where the `run` word and the image sit in a docker or podman `run` or `container run` call whose words start
    at the program, as a ContainerRun; image_index is len(words) when the call names no image. None when the words
    are not such a call."""
    found = container_subcommand(words, CONTAINER_PROGRAMS, ("container",), ("run",))
    if found is None:
        return None
    return ContainerRun(*found)


def _attached_environment_value(word):
    # The value in `--env=NAME` or `-eNAME`, or None when the word is neither.
    if word.startswith("--env="):
        return word[len("--env=") :]
    if word.startswith("-e") and not word.startswith("--"):
        return word[2:]
    return None


def docker_environment_values(words):
    # The value of each -e or --env option of a docker exec or run call: `NAME` or `NAME=value`.
    command_start = docker_command_start(words)
    if command_start is None:
        return []

    values = []
    index = 1
    while index < command_start:
        word = words[index]
        index += 1
        value = None
        if word in ("-e", "--env"):
            value = words[index] if index < command_start else None
            index += 1
        else:
            value = _attached_environment_value(word)
        if value is None and word in DOCKER_VALUE_OPTIONS:
            index += 1
        if value:
            values.append(value)
    return values


def docker_forwarded_variables(words):
    """The names of the host variables that a docker exec or run call passes into the container with `-e NAME`,
    `--env NAME`, `--env=NAME` or `-eNAME` (an option that sets a value, `-e NAME=value`, forwards none). An empty
    set when the words are not such a call."""
    return {value for value in docker_environment_values(words) if "=" not in value}


def docker_set_variables(words):
    """The names of the variables that a docker exec or run call sets inside the container with `-e NAME=value`,
    `--env NAME=value`, `--env=NAME=value` or `-eNAME=value`. An empty set when the words are not such a call."""
    return {value.split("=", 1)[0] for value in docker_environment_values(words) if "=" in value}
