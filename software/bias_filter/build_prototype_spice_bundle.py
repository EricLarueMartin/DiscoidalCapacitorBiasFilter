"""Run ngspice with the prototype field matrix and generate the static result."""
import json

from build_default_bundles import ROOT, write_bundle
from spice_ladder import simulate, spice_runtime_status


WEB = ROOT / "presentations" / "web"
FIELD_ASSIGNMENT = "window.DISCOIDAL_BUNDLED_PROTOTYPE_FIELD_RESULT = "


def portable_result(value):
    """Omit host-local executable paths from the web bundle."""
    if isinstance(value, dict):
        return {key: portable_result(item) for key, item in value.items() if key != "ngspicePath"}
    if isinstance(value, list):
        return [portable_result(item) for item in value]
    return value


def main():
    runtime = spice_runtime_status()
    if not runtime["ngspicePath"]:
        raise RuntimeError("Install ngspice or add its executable directory to PATH.")
    asset = (WEB / "prototype-dp270-field.js").read_text(encoding="utf-8")
    field = json.loads(asset.split(FIELD_ASSIGNMENT, 1)[1].strip().removesuffix(";"))
    network = field["result"]["capacitance"]["capacitance_network"]
    print(f"Running {runtime['ngspiceVersion'] or 'ngspice'} with the prototype field matrix", flush=True)
    result = simulate(field["settings"], network)
    if result["source"] != "ngspice-ac":
        raise RuntimeError(result.get("spiceFallbackReason") or "ngspice AC sweep failed")
    print("AC samples:", len(result["samples"]), "50 Hz:", result["summary"]["at50Hz"], flush=True)
    for key in ("lmfeEverythingTransfer", "lmfeInputPickupTransfer",
                "lmfeCryostatPickupTransfer", "lmfeSignalStep"):
        part = result[key] or {}
        if not part.get("samples"):
            raise RuntimeError(f"{key}: {part.get('error') or 'no samples'}")
    write_bundle(
        WEB / "prototype-dp270-spice.js",
        "DISCOIDAL_BUNDLED_PROTOTYPE_SPICE_RESULT",
        {"settings": field["settings"], "network": network, "result": portable_result(result)},
    )
    print("Wrote prototype-dp270-spice.js", flush=True)


if __name__ == "__main__":
    main()
