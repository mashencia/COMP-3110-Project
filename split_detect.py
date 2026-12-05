'''
Rough outline
Will take candidate line
and then compute levenshtein distance
does it get better or worse by adding line above vs below?
which one improves
and continuously check this
if it went up/stayed the same then break out of loop
questions
- should there be a max amount of lines? avoid entire code takeover
- 
'''

import Levenshtein

def norm_dist(a, b):
    return Levenshtein.distance(a,b)/(max(len(a),len(b), 1)) # 1 is necessary bc a line could be blank

def detect_splits(mapping, old_lines, new_lines):
    # mapping:   {old_no: new_no}    fake step-4 output
    # old_lines: {old_no: text}
    # new_lines: {new_no: text}
    claimed = set(mapping.values())   # lines already matched to some old line
    result = {}

    # goes through each old line + the new line it was matched to
    for old_no, new_no in mapping.items(): # ex mapping.items = (40, 20)
        group = [new_no] # group starts with the singular new line  ex [20]
        best = norm_dist(old_lines[old_no], new_lines[new_no]) # score to beat

        # TODO: cap of number of lines to include in a change is 5, to be tuned based on dataset later
        while len(group) < 5:
            above = min(group) - 1  # smallest line number currently in group - 1
            below = max(group) + 1  # biggest line number currenlty in group + 1

            # initializing above/below levenshtein scores to infinity
            a_score = float("inf")
            b_score = float("inf")

            # if group = [20,21] for ex, this joins together line 20 text with line 21's text
            # adding a space in between them
            group_text = " ".join(new_lines[n] for n in sorted(group))

            if(above in new_lines and above not in claimed):
                joined = new_lines[above] + " " + group_text
                a_score = norm_dist(old_lines[old_no], joined)

            if(below in new_lines and below not in claimed):
                joined = group_text + " " + new_lines[below]
                b_score = norm_dist(old_lines[old_no], joined)

            if a_score <= b_score: # tie goes to above
                if a_score >= best:
                    break
                else:
                    group.append(above)
                    claimed.add(above)
                    best = a_score
            elif b_score < a_score:
                if b_score >= best:
                    break
                else:
                    group.append(below)
                    claimed.add(below)
                    best = b_score

        result[old_no] = sorted(group)

    return result