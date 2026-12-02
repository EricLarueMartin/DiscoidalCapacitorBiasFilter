# 26 mm DP270 prototype

The December 2026 reference design is the coated plastic prototype. Its dimensions are the finished electrical surfaces, including the coating. The model assumes the ground plates contact the tube and keeps the existing ground tube electrical settings.

| Input | Prototype |
| --- | --- |
| Bias plates / ground plates | 10 / 11 |
| Plate thickness / modeled edge radius | 2.0 / 1.0 mm |
| Axial gap / stack length | 1.5 / 72 mm, excluding connectors |
| Ground tube ID / bias plate OD | 26 / 22 mm |
| Ground plate ID / MELF0207 OD | 6.6 / 2.2 mm |
| Centered clearances, core to ground / bias to tube | 2.2 / 2.0 mm |
| Dielectric | 3M DP270, relative permittivity 3.5 at 1 kHz and 23 °C ([3M data sheet](https://multimedia.3m.com/mws/media/2365915O/3m-scotch-weld-epoxy-potting-compound-adhesive-dp270-clear.pdf)) |
| Plate coating | 50 µm shell, conductivity 3.3 × 10⁵ S/m, sheet resistance 0.0606 Ω/square |
| Resistance | Nine interplate MELF0207 sections plus input and output, 10 MΩ each |

The SHV pin and MELF chain provide rigid alignment during cure. A radial core offset of (e) reduces the minimum core clearance to (2.2-e) mm. An offset of 0.2 mm leaves 2.0 mm. The available prototype resistors are 10 MΩ. Higher values are a possible special order.

## Electrical screening at 6 kV

- The filter chain is 110 MΩ. At 1 nA it drops 110 mV total and 10 mV per resistor, excluding the source network.
- The analytical overlap model gives 7.15 pF per axial gap, 14.29 pF per bias node, 142.93 pF total and 0.320 pF of adjacent-node parasitic capacitance.
- The simple voltage-to-gap ratios are 4.00 kV/mm axial, 3.00 kV/mm from bias to tube and 2.73 kV/mm from centered core to ground. These are average gradients along those nominal gaps.
- The coating is an equipotential boundary in the electrostatic model. The sheet resistance comes from the coating conductivity and thickness. The available full-wave solver uses ideal metal electrodes. A thin-shell RF solution and a thermal model with the plastic and coating properties remain open.

## Centered axisymmetric finite-element check

The review calculation uses the repository's Gmsh geometry with linear triangles and the axisymmetric weak form weighted by radius, solved locally using scikit-fem and SciPy. The field solve holds the continuous core envelope and all bias electrodes at 6 kV and the ground surfaces at 0 V. It omits the actual SHV termination, coating edges, joints, voids and off-axis placement. Rounded edges are represented by polygonal arcs.

| Target boundary element size | Triangles | Raw cell peak |
| --- | ---: | ---: |
| 0.100 mm | 105,196 | 5.89 kV/mm |
| 0.050 mm | 414,581 | 6.07 kV/mm |
| 0.025 mm | 1,650,554 | 6.39 kV/mm |

The fine-mesh peak is near the last bias plate rim at radius 10.39 mm and axial position 68.43 mm. The peak changed by 5.3% on the last refinement. The adaptive finite-difference runs missed their convergence tolerance and gave inconsistent peaks, so this review uses the conforming result as a screening estimate. A breakdown or partial-discharge margin requires the as-built geometry and measurements.

The separate capacitance solve treats the interplate core as a dielectric proxy and excites the ten plates and two terminal faces individually. It forms the Maxwell matrix from the cross-energies of the unit-voltage solutions. The 0.025 mm boundary mesh (1,833,810 triangles) gives 18.62 pF at each end bias plate, 18.63 pF at interior bias plates, and 0.152 pF between adjacent bias plates. Coupling from each terminal face to its nearest bias plate is about 0.192 pF. The 0.05-to-0.025 mm refinement changes 50 Hz attenuation by 0.00032 dB.

The existing CAEN source model and 10 m output line with a 10 pF detector load give 33.37 dB of source-to-detector-bias voltage attenuation at 50 Hz and 106.72 dB at 1 kHz. These transfers apply to an upstream voltage excitation in the lumped circuit. Downstream pickup and the LMFE noise contribution have their own transfer paths.

The cryostat pickup defaults are one hundredth of the outside voltage amplitudes. Broadband is 0.5 µV RMS inside versus 50 µV RMS outside. The 50 Hz line is 2 µV RMS inside versus 200 µV RMS outside. These are editable input assumptions.

Ngspice 47 completed the 161-point ladder sweep from 1 Hz to 100 MHz, the LMFE pickup and signal calibration, and the output resistance and capacitance studies. The slideshow's 50 Hz readouts are 33.37 dB from the regulator to the loaded detector bias node and 33.36 dB from the filter input to that node. Applying the configured digital trapezoid to the simulated LMFE transfers gives 39.6 eV RMS of modeled supply and cable noise. Cryostat pickup contributes 19.3 eV RMS, including 0.68 eV RMS at 50 Hz. The modeled allocation is 83.1 eV RMS. These values use the specified input assumptions and the reduced LMFE model.
