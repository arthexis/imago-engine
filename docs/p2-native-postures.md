# Native posture integration (fixed apartment)

The original IMAGOC1 wire remains readable. A new client opts into the
extended map snapshot with sync map2. The map state appends posture and the
reviewed book's map/cell/elevation. The original six fields stay unchanged;
the legacy client neither receives nor advertises posture commands.

Y on a visible mapped furniture event offers its supported actions. Y with
no target opens Posture (crouch/stand); while seated or lying Y opens Posture
regardless of facing. X is unchanged. A crouched actor may inspect underneath
a table through its contextual menu. The table menu exposes Place book only
when the carried fixture book passes the semantic placement check.
The book has one event per supported room; the confirmed snapshot selects
its location and raised sprite. No client-side independent inventory mutation.

The client changes character graphics only from a confirmed receipt and
blocks ordinary movement while resting. The standing native tile mask is
bypassed for a crouched step only after the host confirms the exact destination;
stock move_straight still owns step animation. The temporary through flag is
restored. This is a bounded fixture, not generic dynamic entity projection:
the current sprites are original placeholders, depth is approximate and only
the book and reviewed furniture are supported. No licensed donor content
is added. Host and Ruby interface tests do not prove physical TV acceptance.
