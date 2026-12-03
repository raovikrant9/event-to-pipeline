"""Ways to get an exhibitor list (and booth staff) into the pipeline.

Every extractor returns the same shape, so stage 10 doesn't care where the list came from:

  exhibitor = {company, booth, website, email, city, state, country, categories, source,
               staff: [{first_name, last_name, name, title, email, linkedin_url}]}

- csv_list:    any CSV you have (an export, a copy-paste, a list from the organiser)
- expocad:     the public exhibitor directory + floorplan of an ExpoCAD event
- mapyourshow: booth staff from a MapYourShow exhibitor portal you're logged into
"""
