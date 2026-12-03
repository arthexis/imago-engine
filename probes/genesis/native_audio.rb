# Only reviewed IDs can select local original assets. No remote file paths.
module ImagoAudio
  TRACKS=%w[silence restful domestic transit apartment]
  CUES=%w[none knock door_open door_close transition pickup place paper talk computer fabric step look menu cursor confirm cancel error]
  class << self
    def valid?(track,cue)
      TRACKS.include?(track) && CUES.include?(cue)
    end
    def reset
      @track=nil
    end
    def apply(track,cue)
      return false unless valid?(track,cue)
      # No restart on a same-track step, menu, or repeated response.
      if @track!=track
        if track=="silence"
          Audio.bgm_stop
        else
          Audio.bgm_play("Audio/BGM/Imago_"+track,48,100)
        end
        @track=track
      end
      Audio.se_play("Audio/SE/Imago_"+cue,cue=="step" ? 28 : 65,100) unless cue=="none"
      true
    rescue StandardError
      # Sound is optional: never turn a confirmed gameplay receipt into an error.
      false
    end
  end
end
