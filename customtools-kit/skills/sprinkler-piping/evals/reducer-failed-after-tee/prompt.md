---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

pipe & size v2.1 again: on the last branch the tee at the arm-over came out 32 mm on one side and 25 on the other, no reducer. this shouldnt be allowed. log bits:

```
  row 4 s 14460: 17854981@-1419, 17854980@-1219 L-arm -2050, 17854979@-5853 arm 300
reducer after 17877738: rolled back: The family is connected in a network and can no longer keep the connectivity. Disconnect the family from the network?
reducer after 17877705: 32 -> 25 mm, reducer 17877768, spool 17877765, clear pipe 150 mm
```

tees on that branch are 200 mm apart (min straight 100, drops 25, OH, reducer distance 150 in the dialog). why did it fail and what exactly should the tool do differently? dont change any code, just tell me the cause and the rule you'd apply.
