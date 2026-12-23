# ISA-TR84.00.07-2018: how the program answers it

The requirements are paraphrased in the words of this project; the text of the document is copyright of ISA and is not reproduced. ISA-TR84.00.07 is a technical report (guidance), so "met" means that the program does, or asks the engineer for, what the clause describes. It is not a certificate, and the engineer stays responsible for the study.

**182 points: 143 met, 30 partly, 0 not met, 9 outside the program** (installation, maintenance, tools of others). Tests: `tests/test_isa_compliance.py`. In a study: step Justification, "ISA-TR84.00.07 check"; in the report: section of the same name.

## What is only partly met

| Clause | Requirement | What is there, and what is left to the engineer |
|---|---|---|
| 4 | A criterion that is about preventing the release itself gets no credit from a function that acts only after the release. | The program cannot tell whether the prevented event is upstream of the release: the engineer decides |
| 4 | The harm that remains after a successful FGS action should be considered. | Consequence is asked for; what is left after a successful action is not a field of its own |
| 4.3 Table 1 | Smoke detection at the air intake of buildings. | ISA check "intake": asked for in every indoor zone; smoke detectors are placed by rule and are not mapped |
| 4.4 | Where gas can migrate out of the monitored area, detection inside is supplemented at the perimeter or along the egress path. | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| 4.4 | Detection at receptors such as air intakes. | ISA check "intake": asked for in every indoor zone; smoke detectors are placed by rule and are not mapped |
| 4.5 Table 3 | Toxic philosophies: near the source, at the perimeter, on egress. | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| 4.6 | Hazard assessment takes account of flammability/toxicity, temperature, pressure, frequency, leak size, ignition, accumulation and environment. | Leak size is not modelled; the design cloud stands for it |
| 4.6.6 Table 5 | Leak-size, flame-size, jet and pool fires as other design bases. | Own radiant heat per zone; jet and pool fires are not modelled geometrically |
| 4.6.6 | When a fire scenario is modelled, consider the damage/injury heat levels and the level the detector can see. | Own radiant heat per zone; jet and pool fires are not modelled geometrically |
| 4.6.6 Table 6 | Release-based gas design basis by leak size and rate. | By the size of the design cloud at every confirmed leak; leak size and rate are not modelled |
| 4.6.6 Table 6 | A dense cloud for action and a dilute cloud for alarm may be analysed. | One cloud concentration and one set point (alarm or action) per calculation |
| 4.6.9 | Only detectors that see the same cloud count as redundant in the voting used for availability. | Coverage by three detectors is not counted separately; said beside the choice of 2oo3 |
| 4.6.9 | Compare the availability with its target. | The availability is part of the effectiveness target; no target of its own |
| A | A zone that cannot be characterised simply needs a quantitative assessment. | Asked for grade A* only |
| A.1 Fig A.3 | FP and NBP belong to the volatile constituent above about 3 mol %. | The engineer enters the flash and boiling point of the mixture |
| A.8.2 | Low-congestion or outer areas can be served by perimeter detection. | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| B.2.2 | Real cones are not circular arcs; vendor data are preferred. | Linear drop of the range to the edge of the cone; the polar diagram of the vendor is in Detect3D |
| B.3.1 | 1ooN and 2ooN count. | One cloud concentration and one set point (alarm or action) per calculation |
| B.3.2 | The beam may be weakened or blocked by weather or steel. | Blocked beams are found; loss of signal in fog or dust is a written answer, not a calculation |
| B.4 | Scenario coverage: frequency-weighted share of modelled releases that are detected. | The share is calculated and judged; which plume is detected is entered from the CFD study |
| B.4.1 | Fire scenarios: heat or flame geometry against the detectors. | Left to the engineer (fire geometry, spill area, poisons) |
| B.4.2 | Gas scenarios with leak size, direction and wind. | `core/wind.py`: every source in 16 winds and in calm, with the direction of the opening; the cloud keeps the design size, leak size and dilution are not modelled |
| B.5.1-9 | Drainage and spill area taken into account. | A liquid source is graded down to the floor of the zone; how far the pool runs and the drains are left to the engineer |
| B.5.1-13 | Prevailing wind and calm conditions considered for the first layout. | Left to the engineer (fire geometry, spill area, poisons) |
| B.5.1-16 | Off-axis performance from the vendor. | Linear drop of the range to the edge of the cone; the polar diagram of the vendor is in Detect3D |
| B.5.2-9 | Ventilation: gas detection in ducts and rooms, fans that must start on demand. | ISA check "intake": asked for in every indoor zone; smoke detectors are placed by rule and are not mapped |
| B.5.2-14 | Toxic: detection at entry and exit points. | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| B.5.2-16 | Poisons, dirt and humidity by technology. | Left to the engineer (fire geometry, spill area, poisons) |
| C | Reasons why an action can fail to mitigate: late, too large, wrong place, damaged. | Asked for as basis and confirmation of the value, not reason by reason |
| C Fig C.1 | A larger tree with several outcomes may be used. | One tree with four ends |

## Every clause

| Clause | Requirement | State | Where |
|---|---|---|---|
| Foreword | Up to a risk reduction of 10 the safety-control standard applies; above 10 the process-sector SIS standard applies as well; with no claim, local application standards apply. | met | core/effectiveness.py:evaluate (notes); core/report.py:build_report sec. 11 |
| Introduction | Detector coverage deserves the same rigour as the probability of failure on demand. | met | core/coverage.py:compute, scenario_coverage |
| Introduction | With coverage below 90 % the function cannot reach a risk reduction of 10. | met | core/effectiveness.py:evaluate |
| 3 | Definitions of coverage, availability, mitigation effectiveness and FGS effectiveness (their product). | met | core/effectiveness.py:evaluate |
| 4 | Dependent and common-cause failures between the FGS, the initiating source and the other layers have to be looked at before a product of probabilities is trusted. | met | Case: "shared with" field and PFD of utilities; empty = listed as still to be stated |
| 4 | A criterion that is about preventing the release itself gets no credit from a function that acts only after the release. | partly | The program cannot tell whether the prevented event is upstream of the release: the engineer decides |
| 4 | Event tree from release to detected / available / mitigated outcome. | met | core/effectiveness.py:evaluate branches; core/report.py:build_report sec. 11 |
| 4 | A hazard counts as detected only when the voting is satisfied; the rest is unmitigated. | met | core/coverage.py:achieved; model.py:Philosophy.target_voting |
| 4 | Availability is calculated in the manner of the companion verification report. | met | core/effectiveness.py:pfd |
| 4 | The harm that remains after a successful FGS action should be considered. | partly | Consequence is asked for; what is left after a successful action is not a field of its own |
| 4 | A change in design, use or environment touches coverage, availability and mitigation together, so all are looked at again. | met | `integrity.fingerprint`: a change puts Detect3D results and scenario answers out of date; coverage is taken again |
| 4 | Prefer inherent safety and preventive functions to a high-RRF mitigative FGS. | met | core/effectiveness.py:evaluate (note) |
| 4 | Mechanical integrity and maintenance keep the claimed performance. | outside | - |
| 4.1 | Design, coverage check, availability check and comparison are repeated until the target is met. | met | core/workflow.py:guide; core/integrity.py |
| 4.2 | The philosophy is written first and agrees with the risk criteria of the company. | met | ISA check, point "calibration": asks which company document accepts the table |
| 4.2 | The philosophy says which magnitude of hazard is to be found and which action follows. | met | core/design_basis.py:zone_basis; core/report.py:build_report |
| 4.3 | The actions chosen have to be effective against the hazard. | met | Kind of action (Annex C), its basis and what confirms it are asked for; a new case starts with typical figures and no reference |
| 4.3 Table 1 | Fire philosophies: early fire or developed fire, each with typical technology and use. | met | ISA check "developed": asks for an own design fire or a written reason |
| 4.3 Table 1 | Smoke detection at the air intake of buildings. | partly | ISA check "intake": asked for in every indoor zone; smoke detectors are placed by rule and are not mapped |
| 4.3 | Optical detectors may lose performance in a large smoky fire. | outside | core/coverage.py |
| 4.3 | The philosophy states whether one or several detectors must see the hazard. | met | core/report.py:build_report; app_study.py |
| 4.4 | A cloud of about 5 m in a congested area is the usual dangerous accumulation. | met | core/refdata.py:GAS_CLOUD_BY_CONGESTION |
| 4.4 Table 2 | Gas philosophies: release detection or accumulation detection. | met | `coverage.source_basis`: under release detection the graded volume is that round the sources, under accumulation that round everything; `design_basis.recommend_gas_philosophy` |
| 4.4 Table 2 | Release philosophy puts detectors close to the sources. | met | `coverage.leak_gas_reach`: the design cloud at every confirmed leak has to be noticed |
| 4.4 | Where gas can migrate out of the monitored area, detection inside is supplemented at the perimeter or along the egress path. | partly | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| 4.4 | Accumulation philosophy looks for the volume that can explode, anywhere in the area. | met | core/coverage.py:compute |
| 4.4 | Detection at receptors such as air intakes. | partly | ISA check "intake": asked for in every indoor zone; smoke detectors are placed by rule and are not mapped |
| 4.4 | Voting reduces false action; the alarm may use fewer detectors than the action. | met | model.py Philosophy |
| 4.5 | For toxic gas the target is the smallest release that can injure and therefore needs finding. | met | ISA check "toxic_cloud": the end point or the direct choice has to be written; IDLH and exposure limits in the gas table |
| 4.5 | Direct choice of a cloud (5 m, or 8 m at lower hazard) is an accepted alternative. | met | core/refdata.py |
| 4.5 Table 3 | Toxic philosophies: near the source, at the perimeter, on egress. | partly | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| 4.6 | Hazard assessment takes account of flammability/toxicity, temperature, pressure, frequency, leak size, ignition, accumulation and environment. | partly | Leak size is not modelled; the design cloud stands for it |
| 4.6 | The assessment may be semi-quantitative or fully quantitative. | met | core/ranking.py; core/effectiveness.py:evaluate |
| 4.6 | A semi-quantitative method is calibrated against the risk criteria of the owner. | met | ISA check, point "calibration": asks which company document accepts the table |
| 4.6.1 | Screen all areas from plot plan, flow diagram and heat/material balance to find those that need FGS. | met | zones page; core/streams.py; report inputs table |
| 4.6.2 | List the equipment of the zone with its fluid and conditions. | met | core/report.py:build_report equipment table; core/streams.py |
| 4.6.2 | Describe each hazard scenario: cause, release and consequence. | met | Consequence field of every case, printed in the report |
| 4.6.3 | Set the threshold of the fire that has to be found (radiant heat output). | met | core/design_basis.py:fire_range_factor; core/refdata.py:FIRE_RHO_BY_GRADE |
| 4.6.3 | Dispersion and accumulation depend on density, momentum, congestion and ventilation. | met | core/zone_rules.py; core/design_basis.py |
| 4.6.3 | When a release is modelled, take the extent of the cloud at the alarm set point of the detector. | outside | core/detect3d.py; d3d_setup.py |
| 4.6.3 | Toxic consequence uses recognised injury levels (ERPG, IDLH). | met | ISA check "toxic_cloud": the end point or the direct choice has to be written; IDLH and exposure limits in the gas table |
| 4.6.3 | Judge the outcome without FGS and the escalated outcome. | met | Consequence field of every case, printed in the report |
| 4.6.3 | Occupancy and ignition factors used to lower the frequency need a justification and must be independent. | met | Leak x sources x ignition x presence (`EffectivenessCase.frequency`) and the source of the figures, printed; missing = said so |
| 4.6.4 | The release frequency comes from a recognised source of failure data. | met | Leak x sources x ignition x presence (`EffectivenessCase.frequency`) and the source of the figures, printed; missing = said so |
| 4.6.4 | Add the frequencies of all sources and scenarios that lead to the same consequence. | met | Leak x sources x ignition x presence (`EffectivenessCase.frequency`) and the source of the figures, printed; missing = said so |
| 4.6.5 | If the risk without FGS is tolerable no FGS credit is needed; if not, derive the requirement. | met | core/effectiveness.py:evaluate |
| 4.6.6 | One uniform target for all zones is allowed. | met | core/ranking.py:rank_zone (override) |
| 4.6.6 | Targets may be grades, coverage or effectiveness. | met | core/ranking.py; core/effectiveness.py:evaluate |
| 4.6.6 Table 4 | Coverage is quantified for every function with a claimed risk reduction. | met | Unknown coverage gives no verdict anywhere: screen, guide, report |
| 4.6.6 Table 4 | The coverage used in the claim is the one found for this function. | met | A typed coverage needs its source to pass and is printed beside the calculated one |
| 4.6.6 Table 4 | Availability is at least confirmed by prior use and standards up to 10 and calculated above 10. | met | "Still to be confirmed" until the engineer names what confirms it |
| 4.6.6 Table 4 | The same confirmation for the mitigation action. | met | "Still to be confirmed" until the engineer names what confirms it |
| 4.6.6 | The effectiveness figure includes common cause and dependency. | met | Case: "shared with" field and PFD of utilities; empty = listed as still to be stated |
| 4.6.6 Fig 3 | Worked event tree. | met | core/effectiveness.py:evaluate |
| 4.6.6 | More than about one order of magnitude is hard to reach with a mitigative function. | met | core/effectiveness.py:evaluate (note) |
| 4.6.6 | Under 90 % coverage no RRF of 10. | met | core/effectiveness.py:evaluate |
| 4.6.6 NOTE | Even a perfect FGS can leave an intolerable risk. | met | core/effectiveness.py:evaluate |
| 4.6.6 | State the design-basis hazard clearly for each zone. | met | core/design_basis.py:zone_basis; core/report.py:build_report |
| 4.6.6 Table 5 | Typical design fires 10, 50, 100, 250+ kW by hazard level and purpose. | met | core/refdata.py:FIRE_RHO_BY_GRADE |
| 4.6.6 Table 5 | Leak-size, flame-size, jet and pool fires as other design bases. | partly | Own radiant heat per zone; jet and pool fires are not modelled geometrically |
| 4.6.6 | When a fire scenario is modelled, consider the damage/injury heat levels and the level the detector can see. | partly | Own radiant heat per zone; jet and pool fires are not modelled geometrically |
| 4.6.6 Table 6 | Release-based gas design basis by leak size and rate. | partly | By the size of the design cloud at every confirmed leak; leak size and rate are not modelled |
| 4.6.6 Table 6 | A dense cloud for action and a dilute cloud for alarm may be analysed. | partly | One cloud concentration and one set point (alarm or action) per calculation |
| 4.6.6 Table 6 | Accumulated cloud 5 m, 7-8 m and 10 m for high, medium and low congestion. | met | core/refdata.py:GAS_CLOUD_BY_CONGESTION |
| 4.6.6 Table 6 | Intermediate cloud size with blast modelling to the threshold of severe damage. | met | Zone.gas_cloud_m |
| 4.6.6 | Dispersion of a gas scenario is evaluated to the ignitable and to the detectable fraction of LFL. | outside | - |
| 4.6.6 | The toxic design basis agrees with the exposure levels of the authority. | met | core/refdata.py:TOXIC_GASES; app_study.py set points |
| 4.6.6 | Toxic end points: IDLH for acute, exposure limits for chronic, and the detection threshold. | met | ISA check "toxic_cloud": the end point or the direct choice has to be written; IDLH and exposure limits in the gas table |
| 4.6.7 | The first layout uses the factors of Annex B.5. | met | core/placement.py; optimizer.py |
| 4.6.7 | Fix the total response time from release to completed action. | met | Response time of detector, logic, final element and action against the time allowed: too late = FAIL |
| 4.6.8 | Calculate coverage with a computer model of the area and detector capability. | met | core/coverage.py:compute; core/occlusion.py |
| 4.6.8 | The model uses the actual performance of the detector, including its set point. | met | `coverage.set_point`: the own set point of a flammable gas detector, with its unit, decides what it sees; a toxic one set higher than the study is an open point |
| 4.6.8 | Look at common cause and dependency in the coverage step too. | met | Case: "shared with" field and PFD of utilities; empty = listed as still to be stated |
| 4.6.8 | Compare the coverage with the target and repeat the design. | met | core/report_content.py:summary_rows; report.py:verdict |
| 4.6.8 / B.4 | The scenario result is compared with a target; rare worst cases are not left out silently. | met | Scenario method: the scenario coverage decides the verdict; no scenario or an outdated one is an open point |
| 4.6.9 | PFD of the function is the sum of sensor, logic and final element. | met | core/effectiveness.py:evaluate |
| 4.6.9 | The data and proof-test interval behind the availability are given. | met | Report: "Performance requirements of the functions", one row per function |
| 4.6.9 | Architecture formulas of the companion report. | met | 1oo1, 1oo2, 1oo3, 2oo2, 2oo3; any other name falls back to the voting of the study |
| 4.6.9 | Only detectors that see the same cloud count as redundant in the voting used for availability. | partly | Coverage by three detectors is not counted separately; said beside the choice of 2oo3 |
| 4.6.9 | For energise-to-trip functions the failure data include loss of power and open circuits. | met | Trip mode; energise to trip asks for the PFD of power and wiring |
| 4.6.9 | Motive power, support systems and equipment shared with other layers are part of the calculation. | met | Case: "shared with" field and PFD of utilities; empty = listed as still to be stated |
| 4.6.9 | Compare the availability with its target. | partly | The availability is part of the effectiveness target; no target of its own |
| 4.6.10 | Consider delay of the action and hazards larger than the design basis. | met | Response time of detector, logic, final element and action against the time allowed: too late = FAIL |
| 4.6.10 | As a minimum, examine whether the action can be credited at all. | met | Kind of action (Annex C), its basis and what confirms it are asked for; a new case starts with typical figures and no reference |
| 4.6.11 | Compare the total effectiveness with the requirement and iterate. | met | Unknown coverage gives no verdict anywhere: screen, guide, report |
| 4.6.11 | Check that the response time of the full loop is fast enough, also for a slow evacuation. | met | Response time of detector, logic, final element and action against the time allowed: too late = FAIL |
| 4.6.11 | Bring the results together in a requirements specification of the FGS. | met | Report: "Performance requirements of the functions", one row per function |
| 5 | The philosophy exists before design starts. | met | core/workflow.py:guide |
| 5.1 | Specify voting and set points. | met | core/report.py:build_report |
| 5.1 | Existing equipment may be reused when it fits. | met | model.py info.phase existing |
| 5.1 | Logic solver specification. | outside | - |
| 5.1 | Survivability of the FGS in the event it serves. | outside | - |
| 5.2 | Check the mapping again on the 60 % model. | met | core/report_content.py recommendations |
| 5.2 | State the maintenance and proof-test requirements. | met | Report: "Performance requirements of the functions", one row per function |
| 5.2 | Final check on the 90 % model. | met | core/report_content.py |
| 5.3 | At commissioning the installed type, place, aim and response time are checked and coverage is updated as built. | met | ISA check "asbuilt" and "review"; both in the recommendations of the report |
| 5.4 | Changes go through management of change and the mapping is looked at again. | met | core/integrity.py; report recommendations |
| 5.5 | Assess the FGS periodically (demands, faults, changes). | met | ISA check "asbuilt" and "review"; both in the recommendations of the report |
| A | The example values have to be calibrated by the user before use. | met | ISA check, point "calibration": asks which company document accepts the table |
| A | The semi-quantitative method is meant for a required risk reduction of 10 or less. | met | Above RRF 10: said in the guide and the report, with the coverage that is needed |
| A | Factors of the ranking: equipment, occupancy, ignition, phase, pressure, toxic content, congestion. | met | core/ranking.py:rank_equipment |
| A | A zone that cannot be characterised simply needs a quantitative assessment. | partly | Asked for grade A* only |
| A.1 Fig A.1/A.2 | Base likelihood per equipment type. | met | core/refdata.py:EQUIPMENT_BASE_FREQUENCY |
| A.1 Fig A.3 | Phase from process temperature against flash point and normal boiling point. | met | core/ranking.py:determine_phase |
| A.1 Fig A.3 | FP and NBP belong to the volatile constituent above about 3 mol %. | partly | The engineer enters the flash and boiling point of the mixture |
| A.1 Fig A.3 | A liquid kept below its normal boiling point counts as gas when the ambient temperature is above that boiling point. | met | `ranking.determine_phase` with the ambient temperature of the study |
| A.2 | Occupancy adjustment 0 / -1 / -2. | met | core/refdata.py:OCCUPANCY |
| A.2 NOTE | Occupancy and ease of escape are judged separately and the worse one is used. | met | `Zone.escape`: the worse of occupancy and escape counts |
| A.3 | Ignition adjustment. | met | core/refdata.py:IGNITION |
| A.4 | Pressure adjustment bands. | met | core/refdata.py:PRESSURE_BANDS |
| A.6 | H2S concentration bands. | met | core/refdata.py:H2S_BANDS |
| A.5 | Congestion/confinement adjustment for gas. | met | core/refdata.py:CONGESTION |
| A.7 | Rank is adjusted likelihood plus adjusted consequence. | met | core/ranking.py |
| A.8 | Grade gives the coverage target. | met | core/ranking.py:grade_for |
| A.8.1 Fig A.10 | Fire: A 0.90, B 0.80, C 0.60. | met | core/refdata.py:FIRE_GRADES |
| A.8.1 | Grade A* asks for more than 0.90. | met | A*: more than 90 %, printed "> 90 %"; the 80 % of EGPC is said to be below the ISA target |
| A.8.1 | Minimum design fire to be found per grade. | met | core/refdata.py:FIRE_RHO_BY_GRADE |
| A.8.1 | A* zones exceed grade A, probably need RRF above 10 and get a further study such as QRA, with availability and mitigation targets. | met | ISA check "astar": number of the risk study, in the guide and the report |
| A.8.2 Fig A.11 | Gas: same targets as fire. | met | core/refdata.py:FLAM_GRADES |
| A.8.2 | Low-congestion or outer areas can be served by perimeter detection. | partly | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| A.8.2 | Gas A* as for fire. | met | A*: more than 90 %, printed "> 90 %"; the 80 % of EGPC is said to be below the ISA target |
| A.8.3 | Personal monitors are no part of the fixed coverage. | met | core/coverage.py |
| A.8.3 Fig A.12 | Toxic: thresholds 7.5/5.5/3.5/1.5. | met | core/refdata.py:TOXIC_GRADES |
| A.8.3 | Toxic A* as above. | met | A*: more than 90 %, printed "> 90 %"; the 80 % of EGPC is said to be below the ISA target |
| A.8.3 | The size of the toxic cloud follows from how far the injury concentration of the design scenario reaches; the graded area is taken wide enough for it. | met | ISA check "toxic_cloud": the end point or the direct choice has to be written; IDLH and exposure limits in the gas table |
| B.2.1 | Coverage of a fire detector from its cone, range and line of sight. | met | core/coverage.py:flame_sees; occlusion.py |
| B.2.1 | Range adjusted to the design fire size. | met | core/design_basis.py:fire_range_factor |
| B.2.2 | Fire mapping in three dimensions. | met | core/coverage.py:compute |
| B.2.2 | Results at the height the user asks for. | met | core/coverage.py:slice_counts; app_layout.py height slider |
| B.2.2 | Real cones are not circular arcs; vendor data are preferred. | partly | Linear drop of the range to the edge of the cone; the polar diagram of the vendor is in Detect3D |
| B.2.2 | Dirt, fog, rain and solar background shorten the range and are taken into account. | met | `Zone.optical` with its reason; ISA check "optical" |
| B.2.2 | Height and downward tilt of the detector change the result. | met | core/coverage.py:flame_sees |
| B.2.2 | Each detector can have its own sensitivity. | met | Detector.range_m, hfov, vfov |
| B.2.2 | The range belongs to the test fuel; other fuels need their own range. | met | ISA check "fuel": the document with the range for the fuel of the plant |
| B.2.2 | Several obstruction shapes. | met | core/occlusion.py |
| B.2.2 | Fractions with no, one and two or more fire detectors. | met | core/coverage.py; core/report.py:build_report |
| B.3.1 | Point detector: covered when the cloud at the set-point concentration reaches it; the example is a cloud at a low fraction of LFL. | met | A point detector set above the concentration of the design cloud sees nothing |
| B.3.1 | Open path: concentration times chord compared with the LEL.m set point. | met | core/coverage.py:opgd_sees |
| B.3.1 | Point detector covers centres within half the cloud diameter. | met | core/coverage.py:point_sees |
| B.3.1 | 1ooN and 2ooN count. | partly | One cloud concentration and one set point (alarm or action) per calculation |
| B.3.2 | Gas mapping in three dimensions. | met | core/coverage.py |
| B.3.2 | The beam may be weakened or blocked by weather or steel. | partly | Blocked beams are found; loss of signal in fog or dust is a written answer, not a calculation |
| B.3.2 | Point and open-path detectors are mapped together. | met | core/coverage.py:zone_detectors_for |
| B.3.2 | Gas results at a chosen height. | met | app_layout.py; report.py 463 |
| B.3.2 | Table with fractions for no, one and two or more gas detectors. | met | core/report.py:build_report |
| B.4 | Scenario coverage: frequency-weighted share of modelled releases that are detected. | partly | The share is calculated and judged; which plume is detected is entered from the CFD study |
| B.4.1 | Fire scenarios: heat or flame geometry against the detectors. | partly | Left to the engineer (fire geometry, spill area, poisons) |
| B.4.2 | Gas scenarios with leak size, direction and wind. | partly | `core/wind.py`: every source in 16 winds and in calm, with the direction of the opening; the cloud keeps the design size, leak size and dilution are not modelled |
| B.5.2-9 | Outdoors the first layout follows the prevailing wind and still works in low wind. | met | `core/wind.py`, optimiser and ISA check "wind"; the wind data are for the engineer to enter |
| B.5 | The mapping accounts for local conditions when detectors are placed. | met | core/placement.py; zone_rules.py |
| B.5.1-7 | Boundaries of the area are set by hazard and by common action. | met | zones; zone_rules.py |
| B.5.1-9 | Drainage and spill area taken into account. | partly | Left to the engineer (fire geometry, spill area, poisons) |
| B.5.1-13 | Prevailing wind and calm conditions considered for the first layout. | partly | Left to the engineer (fire geometry, spill area, poisons) |
| B.5.1-14 | Technology fits the fuel and the background. | met | placement.py:unsuitable |
| B.5.1-16 | Off-axis performance from the vendor. | partly | Linear drop of the range to the edge of the cone; the polar diagram of the vendor is in Detect3D |
| B.5.1-17 | Performance under non-ideal conditions. | met | `Zone.optical` with its reason; ISA check "optical" |
| B.5.1-18 | Site temperature, humidity and interference. | outside | - |
| B.5.1-19 | Sources of false alarm such as flares. | met | applications.py; core/design_basis.py |
| B.5.1-20 | Area classification of electrical equipment. | outside | - |
| B.5.1-21 | Voting across zone borders may be used. | met | core/coverage.py:zone_detectors_for (zone_voting) |
| B.5.1-22 | Mounting limits and access. | met | placement.py; optimizer.py |
| B.5.2-9 | Ventilation: gas detection in ducts and rooms, fans that must start on demand. | partly | ISA check "intake": asked for in every indoor zone; smoke detectors are placed by rule and are not mapped |
| B.5.2-10 | Choice of point or open-path technology by the situation. | met | core/placement.py:unsuitable; core/design_basis.py |
| B.5.2-10 | Ultrasonic leak detection as a technology. | met | applications.py G_UGLD |
| B.5.2-12 | Mounting height by gas density, cold vapour included. | met | zone_rules.py; placement.py |
| B.5.2-14 | Toxic: detection at entry and exit points. | partly | `coverage.perimeter_cover`: share of the edge of a toxic zone that is watched at breathing height; which sides, entrances and ways out matter is for the engineer to name |
| B.5.2-15 | Set points chosen with the detector and the purpose. | met | `coverage.set_point`: the own set point of a flammable gas detector, with its unit, decides what it sees; a toxic one set higher than the study is an open point |
| B.5.2-16 | Poisons, dirt and humidity by technology. | partly | Left to the engineer (fire geometry, spill area, poisons) |
| C | Reasons why an action can fail to mitigate: late, too large, wrong place, damaged. | partly | Asked for as basis and confirmation of the value, not reason by reason |
| C cat. 1 | Direct process actions (isolation, blowdown): value above 0 and below 1.0, judged by how well the action limits the harm. | met | 100 % only for suppression designed for the fire; otherwise no verdict |
| C cat. 2 | Non-process actions (deluge, suppression) may be 1.0 only when the hazard is within the design basis and the system is verified for it, with enough medium and energy. | met | 100 % only for suppression designed for the fire; otherwise no verdict |
| C cat. 3 | Evacuation or shelter: normally below 1.0, taken from the results of drills. | met | 100 % only for suppression designed for the fire; otherwise no verdict |
| C Fig C.1 | A larger tree with several outcomes may be used. | partly | One tree with four ends |
| D.1 | Ranking example: wellhead area. | met | core/ranking.py; examples.py |
| D.2 | Quantitative example with geographic coverage. | met | core/effectiveness.py:evaluate |
| D.2 | Build-up of the unmitigated frequency in the example. | met | Leak x sources x ignition x presence (`EffectivenessCase.frequency`) and the source of the figures, printed; missing = said so |
| D.3 | Scenario coverage of the toxic example by wind sector. | met | core/coverage.py:scenario_coverage |
| D.3 | Modified case of the example. | met | Said in the example and in METHODOLOGY_AR.md: the table of the document adds up to 95.1 % |
| E | CFD suits enclosed spaces with predictable air flow. | met | core/design_basis.py:recommend_method |
| E | Assumptions of a CFD study are justified. | met | ISA check "cfd": tool, assumptions, number of cases, ventilation on and off |
| E | Detectors work with the ventilation on and off. | met | ISA check "cfd": tool, assumptions, number of cases, ventilation on and off |
| E | CFD tool validated and run by competent people. | outside | - |
| E | A percentage from a few CFD runs is not a sound score. | met | ISA check "cfd": tool, assumptions, number of cases, ventilation on and off |
