# Business model

**Status: a hypothesis.** ZENORA INFERNO has no customers, pilots, partners or interviews. Every price below is invented to make the reasoning concrete. The competitor notes were written from general knowledge, without web research. Verify them before presenting.

## Recommendation

Start with **teaching and research licences for universities**. They value reproducible experiments, can accept an uncalibrated simulator, and have users who will report problems. Government and fire agencies need validation this product does not have yet.

## Customers

| Segment | Uses it | Decides or pays | Benefits | Value to them | Fit now |
|---|---|---|---|---|---|
| Universities | Students, researchers | Department, lab head | Students | Ready-made fire experiments with seeds and reports | Strong |
| Research institutes | Scientists | Principal investigator, grant | Funders | Provenance and repeatable runs | Strong |
| NGOs | Programme staff | Director, donor | Communities | Clear visuals for awareness and training | Moderate |
| Environmental consultancies | Analysts | Partner | Their clients | Faster first scenarios | Moderate, needs calibration |
| Forest and land agencies | Planners | Procurement | Public | Comparing response policies | Later |
| Disaster-risk teams | Trainers | Government | Responders | Table-top exercises | Later, with professional review |
| Insurers | Risk modellers | Head of risk | Policy holders | Explained risk layers | Later, needs validation |

## Business Model Canvas

| Block | Content |
|---|---|
| Customer segments | University departments and research labs first. Then NGOs and consultancies |
| Value propositions | Data, risk, simulation and allocation in one place. Experiments that separate effect from luck. Every figure labelled by origin |
| Channels | Course pilots, academic workshops, open demo, conference papers |
| Customer relationships | Hands-on onboarding, a shared course pack, public issue tracker |
| Revenue streams | Annual departmental licence. Later: support, custom landscapes, training |
| Key resources | Simulator and optimiser code, data pipeline, domain advisers (not yet recruited) |
| Key activities | Calibration, user research, maintenance, teaching material |
| Key partnerships | None yet. Sought: a fire-science group, a forest department, a data provider |
| Cost structure | Mostly people's time. Then hosting, copilot API use, security and support |

## Revenue options

| Model | For | Against | When |
|---|---|---|---|
| Education and research licence | Low barrier, honest fit | Small budgets, slow calendars | Now |
| Institutional subscription | Predictable | Needs uptime and support | After 3 to 5 real pilots |
| Training packages | Uses what exists | Hard to scale | Alongside pilots |
| Custom geospatial services | Higher value | Pulls time from the product | Selectively |
| Research partnerships | Funds calibration | Slow, grant-dependent | Seek early |
| Enterprise deployment | Largest contracts | Needs validation, security review, liability cover | Not yet |

### Hypothetical prices

| Plan | Who pays | Price (hypothetical) | Includes |
|---|---|---|---|
| Individual | Nobody | Free | Simulations, maps, built-in copilot |
| Course | Department | ₹60,000 a year | 60 seats, experiments, course pack |
| Lab | Research group | ₹1,50,000 a year | Own data and models, team sharing, email support |
| Institution | University | From ₹4,00,000 a year | Own server, onboarding, priority support |

Keep free for research and education: the simulator, method notes, seeds and exports. Possible paid features: team sharing, managed hosting, external copilot, custom landscapes.

**Test the price:** ask ten department heads what they pay for comparable teaching software before quoting anything.

## Costs

| Cost | Local start | Hosted pilot (rough assumption) |
|---|---|---|
| Hosting and database | None, runs on a laptop | ₹3,000 to ₹8,000 a month |
| Storage | Under 100 MB | Small. Satellite data would raise it |
| Copilot API | None, built-in answers | Depends on use. Set a cap |
| Data licences | None, public data | Paid weather tier for commercial use |
| Maintenance, security, support | Team's time | The largest real cost |
| Calibration and validation | Team's time | Needs a scientific partner or grant |

A department can run this on one existing computer, so a pilot can start with almost no cash cost.

## Alternatives

From general knowledge. Check current features and prices.

| Alternative | Known for | Users | Where ZENORA INFERNO could differ |
|---|---|---|---|
| FARSITE and FlamMap (US Forest Service) | Established, validated fire behaviour modelling | Fire analysts | Easier to start with; matched-seed experiments. Far less validated |
| Prometheus (Canada) | National fire growth model | Canadian agencies | Browser-based, allocation comparison |
| Cell2Fire, ELMFIRE | Open research simulators | Researchers | Interface, explanations, teaching use |
| WIFIRE (UC San Diego) | Data-driven fire modelling | Agencies, researchers | Runs offline on one machine |
| Technosylva | Operational fire analytics | Utilities, agencies | Not a competitor at this stage |
| Pano AI, OroraTech | Fire detection by camera or satellite | Agencies, utilities | Different job: detection, not study |

The proposed difference is the **teachable, reproducible comparison of responses, with honest uncertainty**. It is not better fire physics.

## Go to market

| Step | Aim | Continue only if |
|---|---|---|
| 1. Two course pilots | See students use it unaided | Most finish an experiment without help |
| 2. Usability fixes | Remove the top five problems | Lecturers would teach with it again |
| 3. Scientific review | A fire scientist critiques the model | Agreed list of fixes |
| 4. Calibration study | Compare with past fires | Published error, good or bad |
| 5. Paid licences | First three departments | They renew |
| 6. Institutional partnership | A supervised agency study | Formal agreement |

## Readiness

| Area | Today | Needed before operational use |
|---|---|---|
| Scientific validation | None. Direction of response tested | Calibration and independent review |
| Field testing | None | Supervised trials with professionals |
| Data quality | Historic US records, synthetic terrain | Current local data with known accuracy |
| Reliability | Automated tests, one server | Redundancy, monitoring, recovery drills |
| Security | Verified sign-in, roles, audit log | Independent penetration test |
| Legal | Draft terms | Liability, privacy and data licence review |
| Human oversight | Decision support only | Written procedures and trained users |
| Approvals | None | Authorisation from the responsible agency |

**Position it as a research and teaching platform.** Do not market it as fire forecasting or emergency management.
