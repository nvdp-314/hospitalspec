# SDLC Models Guide for Hospital and Healthcare Software

This guide is the knowledge base for Agent 3 (SDLC Recommender). Each section covers one of the eight models the system can recommend. The "Signals" part of each section matches the ideal profile used in scoring/sdlc_scoring.py, so the retrieved text and the numeric scoring agree.

Criteria used throughout: requirement stability (Stab), regulatory or safety criticality (Crit), technical and project risk (Risk), team size (Team), expected change frequency (Chg), time-to-market pressure (TTM), and need for frequent user feedback (Fb). Each is scored from 1 (low) to 5 (high).

## Waterfall

Overview: Waterfall runs the phases strictly in sequence: requirements, design, implementation, testing, deployment and maintenance. Each phase finishes and is signed off before the next one starts, and each produces documents that the next phase depends on.

When it fits: requirements are complete, stable and well understood at the start, the technology is familiar, and the customer does not need to see working software until near the end. It suits fixed-scope, fixed-price contracts such as a government tender with a detailed specification.

Advantages: simple to plan and manage; clear milestones and deliverables; strong documentation, which helps audits and handover; easy to estimate cost and schedule when scope is fixed.

Disadvantages: changes late in the project are expensive; working software appears late, so misunderstandings are found late; testing happens at the end, so defects are costly to fix; poor fit when users cannot describe what they want up front.

Signals in a requirement set: requirements written as a complete, detailed specification; few ambiguities or open questions; low technical risk; little need for user feedback during development; expected change frequency is low; no urgent delivery pressure.

Ideal profile: Stab 5, Crit 3, Risk 1, Team 3, Chg 1, TTM 2, Fb 1.

Hospital software examples: replacing a legacy billing module with a well-defined one, a hospital asset register built from a fixed tender document, a statutory report generator with a fixed format.

## Iterative Waterfall

Overview: Iterative Waterfall keeps the Waterfall phases but adds feedback paths, so defects or gaps found in a later phase can be corrected by going back to an earlier phase. It is the classical waterfall as it is usually practised.

When it fits: requirements are mostly stable but some corrections are expected; the organisation wants the documentation and phase discipline of Waterfall with a controlled way to fix mistakes.

Advantages: keeps phase discipline and documentation; allows correction of errors found later without restarting; easy for stakeholders who are used to document-driven projects.

Disadvantages: still delivers working software late; feedback loops add cost if used often; not suited to requirements that keep changing; risk handling is not explicit.

Signals in a requirement set: a mostly complete specification with a few open issues; moderate number of conflicts that can be resolved during design; limited need for user feedback; moderate compliance needs; medium-sized team.

Ideal profile: Stab 4, Crit 3, Risk 2, Team 3, Chg 2, TTM 2, Fb 2.

Hospital software examples: insurance claim submission system following a published payer format, inventory and procurement for a hospital store, a lab report printing module.

## V-Model

Overview: the V-Model (verification and validation model) pairs every development phase with a matching test phase. Requirements are paired with acceptance testing, system design with system testing, architecture with integration testing and module design with unit testing. Test plans are written at the same time as the specification they verify.

When it fits: the software is safety-critical or heavily regulated, requirements are stable, and every requirement must be traceable to a test. It is widely used for medical device software and other systems where failure can harm a patient and regulators expect traceability and documented verification.

Advantages: strong traceability from requirement to test; defects are prevented early because tests are designed early; produces the evidence auditors and regulators expect; very clear verification at each level.

Disadvantages: rigid, with changes being expensive; working software appears late; heavy documentation load; not suited to exploratory or fast-changing projects.

Signals in a requirement set: many compliance and security requirements; requirements that affect patient safety (dosing, drug interactions, clinical alerts, access to medical records); audit trail and traceability requirements; stable, precise requirements; low tolerance for defects.

Ideal profile: Stab 5, Crit 5, Risk 2, Team 3, Chg 1, TTM 2, Fb 1.

Hospital software examples: prescription and drug-interaction checking, EHR access control and audit logging, medication administration records, software that is regulated as a medical device.

## Prototype Model

Overview: the Prototype model builds a quick, partial version of the system (often just the user interface or key workflows) so users can react to it. Feedback is used to refine the requirements, and the prototype is usually thrown away before the real system is built properly.

When it fits: users cannot clearly state their requirements, the user interface and workflow are the main uncertainty, and early feedback is cheap compared with building the wrong thing.

Advantages: uncovers missing and misunderstood requirements early; users feel involved; reduces the risk of building the wrong product; good for exploring new workflows.

Disadvantages: users may mistake the prototype for the finished product; extra cost of building something that is thrown away; can lead to poor architecture if the prototype is extended instead of rebuilt; documentation is often weak.

Signals in a requirement set: many ambiguities and vague usability requirements; strong focus on user interface and workflow; stakeholders who need to see something before they agree; low regulatory load in the explored part.

Ideal profile: Stab 1, Crit 2, Risk 3, Team 2, Chg 3, TTM 2, Fb 5. The prototype phase adds time before the real build and requirements are frozen once the prototype is accepted, which is why its time-to-market and change-frequency values are lower than Agile's.

Hospital software examples: a new nurse handover screen, a patient self check-in kiosk interface, a dashboard for hospital administrators whose contents are not yet agreed.

## RAD (Rapid Application Development)

Overview: RAD delivers a working system quickly by using reusable components, code generators and low-code tools, short timeboxes, and constant user involvement. Work is often split across small parallel teams.

When it fits: there is strong time pressure, the system can be modularised, users are available to give feedback continuously, and the domain is not safety-critical, so less formal documentation is acceptable.

Advantages: very fast delivery; continuous user feedback; heavy reuse reduces effort; good for internal tools and administrative systems.

Disadvantages: needs skilled developers and committed users; weak for safety-critical or heavily regulated systems because documentation and verification are light; hard to apply to systems that cannot be modularised; can produce scalability or maintainability problems.

Signals in a requirement set: urgent deadline; mostly functional, administrative requirements; low compliance and safety load; requirements that map to standard forms, reports and CRUD screens; users available for frequent review.

Ideal profile: Stab 3, Crit 1, Risk 2, Team 2, Chg 3, TTM 5, Fb 4.

Hospital software examples: a staff duty roster tool, a canteen or visitor pass management app inside a hospital, an internal event or training registration system.

## Incremental / Iterative

Overview: the system is delivered in increments. The core features are built and released first, then each later increment adds functionality. Each increment goes through its own mini life cycle of analysis, design, coding and testing.

When it fits: the main requirements are known but details will evolve, users benefit from getting core features early, and the system can be split into independent modules. It balances predictability with flexibility.

Advantages: working software early; lower initial delivery cost; easier to test and debug smaller increments; feedback from each release shapes the next; risk is spread across increments.

Disadvantages: needs a good overall architecture up front so increments fit together; total cost can be higher than a single delivery; managing many releases needs discipline; interfaces between increments must be planned.

Signals in a requirement set: a clear core with optional extras (MoSCoW Must versus Should and Could); moderate change expected; moderate compliance load; pressure to deliver core features soon; modules that can be separated (booking, reminders, reports).

Ideal profile: Stab 3, Crit 3, Risk 3, Team 3, Chg 3, TTM 4, Fb 3.

Hospital software examples: outpatient appointment scheduling (booking first, then reminders, then analytics), telemedicine consultation added module by module, a hospital management information system rolled out department by department.

## Spiral

Overview: the Spiral model organises development as a series of loops. Each loop has four parts: set objectives, identify and resolve risks (often with prototypes or studies), develop and test, and plan the next loop. Risk analysis drives every decision.

When it fits: the project is large, expensive or high-risk, the technology or approach is new or uncertain, and failures would be costly. It is suited to exploratory systems where risks must be understood before committing.

Advantages: explicit risk management; early prototypes reduce technical uncertainty; flexible to changes between loops; suitable for large, complex and critical projects.

Disadvantages: complex and expensive to manage; depends on risk-analysis expertise; overkill for small or low-risk projects; schedules are harder to predict.

Signals in a requirement set: new or unproven technology (AI, new devices, new integrations); high uncertainty in requirements or feasibility; significant safety or regulatory stakes; large team or budget; requirements about model accuracy, validation or clinical evaluation.

Ideal profile: Stab 2, Crit 4, Risk 5, Team 4, Chg 3, TTM 2, Fb 3.

Hospital software examples: AI-assisted triage or diagnosis support, integration of new IoT patient monitoring devices, a large national health record integration with uncertain interfaces.

## Agile

Overview: Agile (for example Scrum or Kanban) delivers working software in short iterations of one to four weeks, with a prioritised backlog, daily coordination and a review with stakeholders at the end of every iteration. Requirements are expected to change and are refined continuously.

When it fits: requirements are evolving, users or a product owner are available for frequent feedback, the team is small and self-organising, and delivering value early matters more than complete documentation up front.

Advantages: handles changing requirements well; frequent delivery of working software; close collaboration with users; problems are found early through short feedback cycles.

Disadvantages: less up-front documentation, which can be a problem for regulated software unless extra traceability practices are added; needs an engaged product owner; scope and total cost are harder to fix in advance; scaling to large teams needs extra structure.

Signals in a requirement set: evolving or loosely defined requirements; user-facing features where feedback matters; frequent expected changes; small team; product owner or client available weekly; low to moderate regulatory load.

Ideal profile: Stab 1, Crit 2, Risk 3, Team 2, Chg 5, TTM 4, Fb 5.

Hospital software examples: a patient mobile app for viewing reports and booking appointments, a patient feedback and grievance portal, a health awareness or wellness app.

## Choosing between close candidates

V-Model versus Iterative Waterfall: both suit stable requirements. Choose V-Model when patient safety or regulatory verification is central and every requirement needs a matching test; choose Iterative Waterfall when compliance matters but the software does not directly affect clinical decisions.

Incremental versus Agile: both deliver early. Choose Incremental when the core requirements are known and the architecture should be planned up front; choose Agile when requirements are still being discovered and the client can review work every week or two.

Spiral versus Prototype: both reduce uncertainty. Choose Spiral when the uncertainty is about technical feasibility or risk on a large or critical project; choose Prototype when the uncertainty is mainly about what users want from the interface.

RAD versus Agile: both are fast. Choose RAD for administrative tools under a hard deadline that can be built from reusable components; choose Agile for products that will keep evolving after the first release.

Regulated healthcare software and Agile: Agile can still be used for regulated software if traceability, documented verification and change control are added to each iteration. A high criticality score therefore lowers Agile's fit but does not rule it out.
