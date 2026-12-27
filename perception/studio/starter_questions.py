"""Draft a scene-specific factual check. No model calls or game access."""
def draft(scene):
    candidates = {}
    for y in range(scene.height):
        for x in range(scene.width):
            tile = scene.call("inspect_tile", {"x": x, "y": y})
            cell, entities = tile["cell"], tile["entities"]
            if cell.get("unknown"):
                continue
            at = f"at ({x},{y})"
            def offer(label, prompt, answer, priority=0):
                score = (priority, -abs(2*x+1-scene.width)-abs(2*y+1-scene.height))
                if label not in candidates or score>candidates[label][0]:
                    candidates[label] = (score, dict(scene_id=scene.scene_id, id=label,
                                                     question=prompt, answer=str(answer)))
            offer("element",f"What is the exact element ID {at}?",cell["element"])
            if cell['phase']=='liquid':
                offer("liquid",f"Which liquid element ID occupies the cell {at}?",cell["element"])
            if cell['lux'] is not None:
                offer("lux",f"How many lux are recorded {at}? Answer with an integer.",cell['lux'],cell['lux'])
            for kind in ('critter','egg','resource'):
                n=sum(e['kind']==kind for e in entities)
                if n:
                    offer(kind,f"How many distinct {kind} records are there {at}? "
                          "Answer with an integer.",n,n)
            for kind in ('blueprint','plant','building','feature'):
                matches=[e for e in entities if e['kind']==kind and 'utility' not in e]
                if len(matches)==1:
                    e=matches[0]
                    offer(kind,f"What is the exact {kind} ID {at}, excluding utility segments?",e['id'],
                          len(e['cells']))
                    if len(e['cells'])>1:
                        offer("footprint",f"How many cells does the {kind} {at} occupy in this view, "
                              "excluding utility segments? Answer with an integer.",len(e['cells']),len(e['cells']))
            badges=[e['badge'] for e in entities if e.get('badge')]
            if len(badges)==1:
                offer("status",f"What is the exact recorded badge label {at}?",badges[0])
            if len(entities)>=2 and x+3<=scene.width and y+3<=scene.height:
                window=scene.call('inspect_region',dict(x=x,y=y,width=3,height=3))
                if not any(c.get('unknown') for row in window['rows'] for c in row):
                    count=sum(e['kind']=='critter' for e in window['entities'])
                    if count>0:
                        offer("region",f"How many critters are recorded from ({x},{y}) through "
                              f"({x+2},{y+2}) inclusive? Count stacked critters separately. "
                              "Answer with an integer.",count,count)
            for net in ('liquid','gas','wire','rail','automation'):
                links=[e['utility']['connections'] for e in entities if e.get('utility',{}).get('network')==net]
                if len(links)==1 and links[0]:
                    offer("links",f"Which directions have verified {net} segment connections {at}? "
                          "Use uppercase letters in NESW order with no spaces.",links[0],len(links[0]))
    if not candidates:
        raise ValueError('no visible cells')
    return [question for _,question in candidates.values()]
