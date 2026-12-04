#!/usr/bin/env python3
"""Record the IDs used by Docker's classic and containerd image stores."""
import json
from pathlib import Path
import re
import sys
import tarfile


def build_identities(archive_path, references):
    identities = {ref: set() for ref in references}
    with tarfile.open(archive_path, "r:gz") as archive:
        manifest = json.load(archive.extractfile("manifest.json"))
        for image in manifest:
            config = Path(image["Config"]).stem
            if not re.fullmatch(r"[a-f0-9]{64}", config):
                raise ValueError(f"Invalid image config digest {config}")
            for reference in image["RepoTags"] or []:
                if reference in identities:
                    identities[reference].add(f"sha256:{config}")

        # Legacy Docker archives contain the config digest but no OCI index.
        try:
            index = archive.extractfile("index.json")
        except KeyError:
            index = None
        if index is not None:
            for descriptor in json.load(index)["manifests"]:
                name = descriptor.get("annotations", {}).get("io.containerd.image.name", "")
                reference = name.removeprefix("docker.io/")
                if reference in identities:
                    digest = descriptor["digest"]
                    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
                        raise ValueError(f"Invalid OCI manifest digest for {reference}")
                    identities[reference].add(digest)

    missing = [ref for ref, ids in identities.items() if not ids]
    if missing:
        raise ValueError(f"Missing bundled image identities for {', '.join(missing)}")
    return {ref: sorted(ids) for ref, ids in identities.items()}


if __name__ == "__main__":
    archive_path, output_path, *references = sys.argv[1:]
    identities = build_identities(archive_path, references)
    Path(output_path).write_text(json.dumps(identities, indent=2, sort_keys=True) + "\n")
