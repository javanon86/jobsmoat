"""Career moves: for each occupation family, related families worth moving toward.

Hand-built for v0, based on transferable strengths (people skills, detail work,
hands-on aptitude). The O*NET task- and skill-overlap model replaces this later.
Each move: target family key, why it fits, and a search term for that kind of job.
"""

MOVES: dict[str, list[dict]] = {
    # --- High AI impact roles: point toward durable work that uses the same strengths
    "telemarketing": [
        {"family": "sales", "why": "Your phone and persuasion skills carry into relationship selling", "search": "outside sales"},
        {"family": "public_safety", "why": "Staying calm on the phone is the core of emergency dispatch", "search": "dispatcher"},
        {"family": "allied_health", "why": "Patient-facing clinics value strong communicators", "search": "medical assistant"},
    ],
    "transcription": [
        {"family": "public_safety", "why": "Fast, accurate typing under pressure suits emergency dispatch", "search": "dispatcher"},
        {"family": "allied_health", "why": "Medical terminology and detail work transfer to clinical support", "search": "medical assistant"},
    ],
    "medical_admin": [
        {"family": "allied_health", "why": "You already know medical workflows; clinical roles add hands-on care", "search": "medical assistant"},
        {"family": "patient_care", "why": "Short certificate programs lead into direct patient care", "search": "patient care technician"},
        {"family": "allied_health", "why": "Phlebotomy is a fast, in-demand step into healthcare", "search": "phlebotomist"},
    ],
    "customer_service": [
        {"family": "patient_care", "why": "Patience and empathy are the heart of patient care", "search": "certified nursing assistant"},
        {"family": "public_safety", "why": "Handling tough calls translates directly to dispatch", "search": "dispatcher"},
        {"family": "maintenance_repair", "why": "Customer-facing technicians combine people skills with hands-on work", "search": "field service technician"},
        {"family": "sales", "why": "Knowing what customers need is the start of account management", "search": "account manager"},
    ],
    "clerical": [
        {"family": "allied_health", "why": "Organized, detail-minded people do well in clinic roles", "search": "medical assistant"},
        {"family": "education_childcare", "why": "Classrooms need organized support staff", "search": "teaching assistant"},
        {"family": "management", "why": "Running an office is a step toward operations management", "search": "office manager"},
    ],
    "back_office_finance": [
        {"family": "management", "why": "Process and numbers experience suits operations leadership", "search": "operations manager"},
        {"family": "engineering_physical", "why": "Compliance and detail work carry into inspection", "search": "inspector"},
        {"family": "sales", "why": "Product knowledge in finance and insurance helps in client-facing roles", "search": "account manager"},
    ],
    "legal_support": [
        {"family": "behavioral_health", "why": "Case work and advocacy skills fit case management", "search": "case manager"},
        {"family": "engineering_physical", "why": "Reading rules closely is the core of code and safety inspection", "search": "inspector"},
        {"family": "management", "why": "Coordinating complex cases builds operations skills", "search": "operations manager"},
    ],
    "content": [
        {"family": "education_childcare", "why": "Explaining ideas clearly is the heart of teaching", "search": "teacher"},
        {"family": "sales", "why": "Storytelling skills win clients in relationship sales", "search": "account executive"},
        {"family": "management", "why": "Leading creative projects builds people-management skills", "search": "manager"},
    ],
    "pharmacy_tech": [
        {"family": "patient_care", "why": "Your clinical knowledge transfers to direct patient care", "search": "patient care technician"},
        {"family": "allied_health", "why": "Lab and specimen work builds on pharmacy precision", "search": "phlebotomist"},
    ],
    "software_it": [
        {"family": "skilled_trades", "why": "Low-voltage and smart-building work rewards technical minds", "search": "low voltage technician"},
        {"family": "maintenance_repair", "why": "Troubleshooting skills transfer to field equipment", "search": "field service technician"},
        {"family": "engineering_physical", "why": "Systems thinking fits engineering roles with field work", "search": "field engineer"},
    ],
    "analysis": [
        {"family": "engineering_physical", "why": "Analytical rigor suits safety and inspection roles", "search": "safety specialist"},
        {"family": "management", "why": "Turning data into decisions is what operations leaders do", "search": "operations manager"},
    ],
    "retail_cashier": [
        {"family": "patient_care", "why": "Customer care skills carry into caregiving, often with paid training", "search": "nursing assistant"},
        {"family": "skilled_trades", "why": "Apprenticeships pay you while you learn a trade", "search": "apprentice"},
        {"family": "hospitality", "why": "Kitchen roles build hands-on skills and move up fast", "search": "line cook"},
    ],
    "production": [
        {"family": "skilled_trades", "why": "Shop-floor experience is a head start in the trades", "search": "apprentice electrician"},
        {"family": "maintenance_repair", "why": "Keeping machines running is a natural next step", "search": "maintenance technician"},
    ],
    "transportation": [
        {"family": "maintenance_repair", "why": "Knowing vehicles from the driver's seat helps in repair", "search": "diesel mechanic"},
        {"family": "construction_field", "why": "Equipment operation builds on driving skills", "search": "heavy equipment operator"},
    ],
    "sales": [
        {"family": "management", "why": "Hitting targets and leading accounts builds toward management", "search": "operations manager"},
        {"family": "skilled_trades", "why": "Service businesses value technicians who can also sell", "search": "solar installer"},
    ],
    "management": [
        {"family": "construction_field", "why": "Leading people and schedules suits site supervision", "search": "superintendent"},
        {"family": "management", "why": "Hands-on operations leadership holds up well", "search": "general manager"},
    ],
    "hospitality": [
        {"family": "personal_services", "why": "Service skills carry into personal care and fitness", "search": "personal trainer"},
        {"family": "patient_care", "why": "Caring for guests translates to caring for clients", "search": "caregiver"},
        {"family": "management", "why": "Restaurant experience leads to running the floor", "search": "restaurant manager"},
    ],

    # --- Already durable: stronger roles in the same field and close neighbors
    "skilled_trades": [
        {"family": "skilled_trades", "why": "Licensed and senior trade roles score even higher", "search": "journeyman"},
        {"family": "construction_field", "why": "Trade experience leads into site supervision", "search": "foreman"},
    ],
    "patient_care": [
        {"family": "patient_care", "why": "Advanced and specialty care roles score even higher", "search": "registered nurse"},
        {"family": "behavioral_health", "why": "Care skills carry into counseling and case work", "search": "case manager"},
    ],
    "public_safety": [
        {"family": "public_safety", "why": "Specialized and senior roles in public safety", "search": "firefighter"},
        {"family": "patient_care", "why": "Emergency skills transfer to paramedic work", "search": "paramedic"},
    ],
    "maintenance_repair": [
        {"family": "skilled_trades", "why": "A trade license adds to your edge", "search": "electrician"},
        {"family": "maintenance_repair", "why": "Specialized equipment technicians are in demand", "search": "field service technician"},
    ],
    "construction_field": [
        {"family": "construction_field", "why": "Supervision roles build on site experience", "search": "superintendent"},
        {"family": "skilled_trades", "why": "Licensed trades pair well with site experience", "search": "electrician"},
    ],
    "personal_services": [
        {"family": "personal_services", "why": "Grow into specialty or senior service roles", "search": "massage therapist"},
    ],
    "behavioral_health": [
        {"family": "behavioral_health", "why": "Licensed clinical roles score even higher", "search": "therapist"},
        {"family": "education_childcare", "why": "Counseling skills fit special education", "search": "special education"},
    ],
    "education_childcare": [
        {"family": "education_childcare", "why": "Specialized teaching roles are in demand", "search": "special education teacher"},
        {"family": "behavioral_health", "why": "Working with kids leads into counseling and behavior support", "search": "behavior technician"},
    ],
    "allied_health": [
        {"family": "patient_care", "why": "Clinical experience is a step toward nursing", "search": "nurse"},
        {"family": "allied_health", "why": "Imaging and lab specialties pay more", "search": "sonographer"},
    ],
    "agriculture_grounds": [
        {"family": "agriculture_grounds", "why": "Specialized roles like arborist score higher", "search": "arborist"},
        {"family": "construction_field", "why": "Outdoor work leads into equipment and site roles", "search": "heavy equipment operator"},
    ],
    "engineering_physical": [
        {"family": "construction_field", "why": "Field engineering leads into project leadership", "search": "construction manager"},
        {"family": "engineering_physical", "why": "Inspection and field roles keep you on site", "search": "inspector"},
    ],
}
