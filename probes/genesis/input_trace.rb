# Lab-only, passive input trace. Load before the pairing screen and all scenes.
# One sample per existing Input.update. Never consume or synthesize input.
module ImagoInputTrace
  ROOT=File.directory?("/Save") ? "/Save/ImagoContext" : "ImagoContext"
  LOG=File.join(ROOT,"input-trace.tsv")
  LOGICAL=%w[DOWN LEFT RIGHT UP A B C X Y Z L R SHIFT CTRL ALT F5 F6 F7 F8 F9]
  class << self
    def initialize_trace
      @logical=LOGICAL.select{|k|Input.const_defined?(k)}.map{|k|[k,Input.const_get(k)]}
      @raw=defined?(Input::Controller) && Input::Controller.respond_to?(:raw_button_states)
      @previous={};@held_since={};@sample=0
      @file=File.open(LOG,"ab")
      @file.sync=true
      @file.write("# imago-input-v1\tlogical=RGSS\traw=mkxp-controller-index (after frontend mapping)\traw_available=#{!!@raw}\n")
      @file.write("time_ms\tsample\tframe\tscene\tmap\tx\ty\tsource\tbutton\tedge\theld_ms\tdir4\tdir8\n")
    end
    def sample
      return if @disabled
      initialize_trace unless @file
      @sample+=1
      # Wall time permits correlation with the broker; sample is authoritative
      # for ordering even if the system clock moves backwards.
      ms=(Time.now.to_f*1000).to_i
      scene=defined?(SceneManager) && SceneManager.scene ? SceneManager.scene.class.to_s : "-"
      map=$game_map ? $game_map.map_id : "-"
      x=$game_player ? $game_player.x : "-"
      y=$game_player ? $game_player.y : "-"
      frame=Graphics.frame_count
      dir4=Input.dir4;dir8=Input.dir8
      rows=[]
      if defined?(ImagoControllerLifecycle)
        state=ImagoControllerLifecycle.state || "unknown"
        generation=ImagoControllerLifecycle.generation || 0
        if [state,generation]!=@connection
          rows << ["connection","port1",state,generation]
          @connection=[state,generation]
        end
      end
      @logical.each do |name,key|
        pressed=!!Input.press?(key)
        triggered=!!Input.trigger?(key)
        edge(rows,"logical",name,pressed,triggered,ms)
      end
      if @raw
        begin
          states=Input::Controller.raw_button_states
          raise "unexpected raw controller data" unless states.is_a?(Array) && states.size<=256
          @raw_error=false
          states.each_with_index{|pressed,i|edge(rows,"raw",i.to_s,!!pressed,false,ms)}
          # Treat disappearance of a formerly exposed button as a release.
          @previous.keys.select{|k|k[0]=="raw" && k[1].to_i>=states.size}.each do |k|
            edge(rows,k[0],k[1],false,false,ms)
          end
        rescue StandardError => e
          # A transient unplug must not disable raw tracing permanently.
          @file.write("# raw unavailable: #{e.class}\n") unless @raw_error
          @raw_error=true
          @previous.keys.select{|k|k[0]=="raw"}.each{|k|edge(rows,k[0],k[1],false,false,ms)}
        end
      end
      if defined?(ImagoAim)
        # Trace the sampled stick direction independently of logical movement.
        ImagoAim.sample
        edge(rows,"modifier","ground",!!ImagoAim.ground?,false,ms)
        %w[downleft down downright left right upleft up upright].zip([1,2,3,4,6,7,8,9]).each{|name,dir|edge(rows,"aim",name,ImagoAim.held==dir,false,ms)}
      end
      unless rows.empty?
        prefix=[ms,@sample,frame,scene,map,x,y]
        @file.write(rows.map{|row|(prefix+row+[dir4,dir8]).join("\t")+"\n"}.join)
      end
    rescue StandardError => e
      # Debug logging must not break ordinary gameplay. Surface failure once.
      @disabled=true
      begin
        @file.write("# trace stopped: #{e.class}\n") if @file
        @file.close if @file
      rescue StandardError
      end
      warn("Imago input trace stopped: #{e.class}")
    end
    def edge(rows,source,name,pressed,triggered,ms)
      k=[source,name];old=@previous[k] || false
      if pressed && (!old || triggered)
        @held_since[k]=ms
        rows << [source,name,"press","-"]
      elsif !pressed && old
        start=@held_since.delete(k)
        rows << [source,name,"release",start ? [ms-start,0].max : "-"]
      elsif triggered && !pressed
        # A runtime-reported trigger that is no longer held is still evidence.
        rows << [source,name,"trigger","-"]
      end
      @previous[k]=pressed
    end
  end
end
module Input
  class << self
    alias imago_trace_original_update update
    def update
      result=imago_trace_original_update
      ImagoInputTrace.sample
      result
    end
  end
end
