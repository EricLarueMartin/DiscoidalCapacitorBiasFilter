"""Bundle the centered coated-plate prototype FEM for static web hosting.

Requires Gmsh, scikit-fem, SciPy, and NumPy.
"""
import argparse
import json

import gmsh
import numpy as np
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
from skfem import Basis, BilinearForm, ElementTriP1, MeshTri, asm
from skfem.helpers import dot, grad

import axisymmetric_model as m
import fenicsx_solver as f

p = m.load_parameters(m.DEFAULT_PARAMETERS)
length = m.stack_length_mm(p)
centers = m.plate_centers(p)
core = p["core_od_mm"] / 2
tol = 1e-7


def compute(ratio, cap):
    try:
        mesh_sizes = f._build_gmsh_model(
            {**p, "mesh_edge_radius_ratio": ratio}, {"gmsh": gmsh}, include_core_dielectric=cap
        )
        tags, points, _ = gmsh.model.mesh.getNodes()
        tris = gmsh.model.mesh.getElementsByType(2)[1].reshape(-1, 3)
        order = np.argsort(tags)
        cells = order[np.searchsorted(tags[order], tris)]
        mesh = MeshTri(points.reshape(-1, 3)[:, :2].T, cells.T).remove_unused_nodes()
    finally:
        if gmsh.isInitialized():
            gmsh.finalize()
    basis = Basis(mesh, ElementTriP1(), intorder=4)
    epoxy_epsr = p["epoxy_epsr"]
    core_epsr = m.core_capacitance_epsr(p)

    @BilinearForm
    def energy(u, v, w):
        eps = np.where(w.x[0] < core, core_epsr, epoxy_epsr) if cap else epoxy_epsr
        return eps * w.x[0] * dot(grad(u), grad(v))

    stiffness = asm(energy, basis).tocsr()
    boundary = mesh.boundary_nodes()
    r, z = mesh.p[:, boundary]
    ground = abs(r - p["tube_id_mm"] / 2) < tol
    hv = (abs(r - core) < tol) if not cap else np.zeros_like(ground)
    electrodes = []
    for kind, center in centers:
        if kind == "hv":
            mask = (
                (abs(z - center) <= m.bias_plate_thickness_mm(p) / 2 + tol)
                & (r <= p["hv_plate_od_mm"] / 2 + tol)
            )
            hv |= mask
            electrodes.append(boundary[mask])
        else:
            ground |= (
                (abs(z - center) <= m.ground_plate_thickness_mm(p) / 2 + tol)
                & (r >= p["ground_plate_inner_diameter_mm"] / 2 - tol)
            )
    if cap:
        input_face = boundary[(abs(z) < tol) & (r <= core + tol)]
        output_face = boundary[(abs(z - length) < tol) & (r <= core + tol)]
        electrodes = [input_face, *electrodes, output_face]
    else:
        electrodes = [boundary[hv]]

    fixed = np.unique(np.concatenate([boundary[ground], *electrodes]))
    interior = np.setdiff1d(np.arange(mesh.nvertices), fixed)
    voltage = np.zeros((mesh.nvertices, len(electrodes)))
    for index, nodes in enumerate(electrodes):
        if not len(nodes) or np.intersect1d(nodes, boundary[ground]).size:
            raise ValueError("Prototype electrode boundary tagging failed")
        voltage[nodes, index] = 1.0
    interior_stiffness = stiffness[interior][:, interior].tocsc()
    voltage[interior] = splu(interior_stiffness).solve(-stiffness[interior][:, fixed] @ voltage[fixed])
    if cap:
        maxwell = (voltage.T @ (stiffness @ voltage)) * (2 * np.pi * m.EPSILON_0_PF_PER_MM)
        mutual = np.maximum(-maxwell, 0)
        np.fill_diagonal(mutual, 0)
        ground_pf = maxwell.sum(axis=1)
        return {
            "method": "axisymmetric-gmsh-scikit-fem",
            "node_ground_pf": ground_pf[1:-1].tolist(),
            "mutual_pf_matrix": mutual[1:-1, 1:-1].tolist(),
            "electrical_node_ground_pf": ground_pf.tolist(),
            "electrical_mutual_pf_matrix": mutual.tolist(),
            "energy_solve_count": len(electrodes),
            "energy_solve_count_without_symmetry": len(electrodes),
        }
    gradients = basis.interpolate(voltage[:, 0]).grad
    field_kv_mm = np.linalg.norm(gradients, axis=0).max(axis=1) * p["bias_voltage_v"] / 1000
    centroids = mesh.p[:, mesh.t].mean(axis=1)
    return sampled_field(mesh, voltage[:, 0], field_kv_mm, centroids, mesh_sizes)


def sampled_field(mesh, voltage, field_kv_mm, centroids, mesh_sizes):
    # The browser draws a compact rectangular grid. Keep the peak from the
    # underlying FEM mesh, independently of the display grid resolution.
    nr, nz = 111, 361
    radii = np.linspace(0.0, p["tube_id_mm"] / 2 + p["tube_wall_thickness_mm"], nr)
    axial = np.linspace(0.0, length, nz)
    points = np.stack(np.meshgrid(radii, axial, indexing="ij"), axis=-1).reshape(-1, 2)
    classified = [m.classify_point(p, r, z) for r, z in points]
    labels = np.array([label for label, _ in classified])
    in_epoxy = labels == "dielectric"
    sample_points = points[in_epoxy]

    # Find a containing triangle among nearby centroids. A sample in the small
    # sliver between the analytical and faceted boundaries uses the nearest
    # triangle, projecting its barycentric weights to the triangle.
    _, nearby = cKDTree(centroids.T).query(sample_points, k=24)
    triangles = mesh.t.T[nearby]
    vertices = mesh.p.T[triangles]
    a, b, c = (vertices[:, :, j] for j in range(3))
    ab, ac, aq = b - a, c - a, sample_points[:, None, :] - a
    def cross(u, v):
        return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    denominator = cross(ab, ac)
    wb = cross(aq, ac) / denominator
    wc = cross(ab, aq) / denominator
    weights = np.stack([1 - wb - wc, wb, wc], axis=-1)
    inside = np.min(weights, axis=-1) >= -1e-9
    row = np.arange(len(nearby))
    selected = inside.argmax(axis=1)
    weights = np.clip(weights[row, selected], 0, 1)
    weights /= weights.sum(axis=1, keepdims=True)
    sample_voltage = np.zeros(len(points))
    sample_voltage[labels == "hv"] = p["bias_voltage_v"]
    sample_voltage[in_epoxy] = (weights * voltage[triangles[row, selected]]).sum(axis=1) * p["bias_voltage_v"]
    sample_field = np.zeros(len(points))
    sample_field[in_epoxy] = 1000 * field_kv_mm[nearby[row, selected]]

    peak_index = field_kv_mm.argmax()
    peak = float(1000 * field_kv_mm[peak_index])
    location = dict(zip(("r", "z"), centroids[:, peak_index].tolist()))
    return {
        "source": "bundled-prototype-fea",
        "solver": "axisymmetric-gmsh-scikit-fem",
        "solverStatus": {"effective": "scikit-fem", "reason": "Centered prototype screening with equipotential electrodes."},
        "parameters": p,
        "grid": {
            "nr": nr, "nz": nz, "dr": float(radii[1]), "dz": float(axial[1]),
            "rCoords": radii.tolist(), "zCoords": axial.tolist(),
            "labels": labels.reshape(nr, nz).tolist(),
            "bounds": {"rMax": float(radii[-1]), "zMin": 0, "zMax": length},
            "mesh": {**mesh_sizes, "cells": mesh.nelements},
        },
        "field": np.round(sample_field.reshape(nr, nz), 1).tolist(),
        "potential": np.round(sample_voltage.reshape(nr, nz), 1).tolist(),
        "maxField": peak, "maxLocation": location,
        "dielectricPeaks": {"epoxy": {"maxField": peak, "maxLocation": location}},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mesh-ratio", type=float, default=0.025)
    args = parser.parse_args()
    result = compute(args.mesh_ratio, False)
    print("Sampled prototype field and potential", flush=True)
    network = compute(args.mesh_ratio, True)
    mutual = np.array(network["mutual_pf_matrix"])
    result["capacitance"] = {
        "method": network["method"],
        "total_pf": sum(network["node_ground_pf"]),
        "parasitic_pf": float(np.diag(mutual, 1).mean()),
        "capacitance_network": network,
    }
    bundle = {
        "format": "discoidal-capacitor-bias-filter-bundled-field",
        "version": 2,
        "settings": m.load_parameters(m.DEFAULT_PARAMETERS),
        "result": result,
    }
    output = m.ROOT / "presentations/web/prototype-dp270-field.js"
    output.write_text(
        "// Generated by software/bias_filter/build_prototype_field_bundle.py\n"
        "window.DISCOIDAL_BUNDLED_PROTOTYPE_FIELD_RESULT = "
        + json.dumps(bundle, allow_nan=False, separators=(",", ":")) + ";\n",
        encoding="utf-8", newline="\n",
    )
    print(output)


if __name__ == "__main__":
    main()
