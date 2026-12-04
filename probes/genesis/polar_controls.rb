# Semantic input names, independent of RGSS's historical A/B/C labels.
# Preserve the already-configured Look/Interact guest bindings. The device
# adapter maps physical buttons to these guest keys (see controller acceptance).
module ImagoControls
  VEIL=Input::X       # physical X: observe
  # The shipped webOS frontend delivers the labelled A as guest B and
  # labelled B as guest C. Keep the desktop fixture's bindings separate.
  TV_FACE_BUTTONS=defined?(IMAGO_TV_LABELLED_FACE_BUTTONS) && IMAGO_TV_LABELLED_FACE_BUTTONS
  DAGGER=TV_FACE_BUTTONS ? Input::B : Input::C  # physical A: interrupt / cancel
  CUP=TV_FACE_BUTTONS ? Input::C : Input::B     # physical B: internal / continue
  # The TV's west face button reaches RetroPad X, which is RGSS A.
  # RGSS Y is the stick click on mkxp-z, not the labelled Y face button.
  THREAD=TV_FACE_BUTTONS ? Input::A : Input::Y

  NAVIGATION=%w[posture inventory memories visit_request].freeze
  DETAILS={
    "posture"=>"Choose how to position your body.",
    "inventory"=>"Review the objects you are carrying.",
    "memories"=>"Review your memories.",
    "pour_glass"=>"Tilt the glass jug to fill a nearby glass.",
    "visit_invite"=>"Invite the neighbor inside.",
    "visit_fetch"=>"Borrow the jug and fill it yourself.",
    "visit_refuse"=>"Tell the neighbor you have no water.",
    "visit_return"=>"Hand the jug back.",
    "visit_dismiss"=>"End the visit politely.",
    "open"=>"Open this door if it is available.",
    "close"=>"Close this door if it is available.",
    "traverse"=>"Pass through the opening into the connected space.",
    "take"=>"Lift or store this object if you can carry it.",
    "drop_auto"=>"Put this object down on a free nearby floor position.",
    "place_book"=>"Place the carried book on the selected surface.",
    "read"=>"Read the available text.",
    "eat"=>"Eat one portion of food.",
    "drink"=>"Drink one portion of water.",
    "refill"=>"Fill the bottle from a nearby water source.",
    "talk"=>"Speak to this person.",
    "operate"=>"Attempt to operate this object.",
    "sit"=>"Attempt to occupy this seat.",
    "lie"=>"Attempt to lie down on this bed.",
    "stand"=>"Return to a standing posture if there is clearance.",
    "crouch"=>"Lower your body and your viewpoint.",
    "under"=>"Inspect the visible space beneath this object."
  }.freeze
  class << self
    def decision
      # An interruption wins over any simultaneous affirmative input.
      return :cancel if Input.trigger?(DAGGER)
      return :expand if Input.trigger?(THREAD)
      return :inspect if Input.trigger?(VEIL)
      return :continue if Input.trigger?(CUP)
      nil
    end
    def navigates?(verb);NAVIGATION.include?(verb) || verb.start_with?("item:") || verb.start_with?("memory:") || verb.start_with?("mempage:");end
    def description(verb);DETAILS[verb] || "Review the selected option.";end
  end
end
