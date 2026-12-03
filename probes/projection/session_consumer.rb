# Reviewed, single-door snapshot/delta consumer. No executable wire content.
class ImagoSessionProjection
  attr_reader :sequence,:revision,:condition,:error
  def initialize(root,runtime,assets,hashes,renderer)
    raise ArgumentError unless /\A[0-9a-f]{32}\z/.match(runtime)
    @root,@runtime,@assets,@hashes,@renderer=root,runtime,assets,hashes,renderer
    @world=nil
    @sequence,@revision,@condition=0,0,"intact"
    @record,@receipt,@error=nil,nil,nil
    File.open(File.join(root,"ready"),"wb"){|f|f.write("IMAGOP2 READY #{@runtime}\n")}
  end
  def poll
    @error=nil
    record=File.open(File.join(@root,"projection"),"rb"){|f|f.read(513)}
    m=record && record.bytesize<=512 && /\AIMAGOP2 (snapshot|delta) ([0-9a-f]{32}) ([0-9a-f]{32}) ([1-9][0-9]{0,8}) ([1-9][0-9]{0,8}) (intact|cracked) ([0-9a-f]{64})\n\z/.match(record)
    unless m && m[3]==@runtime && m[7]==@hashes[m[6]]
      @error="invalid";return
    end
    if record==@record && @receipt
      write_receipt;return
    end
    kind,world,seq,rev,condition=m[1],m[2],m[4].to_i,m[5].to_i,m[6]
    unless (kind=="snapshot" && @sequence==0 && seq==1) ||
           (kind=="delta" && world==@world && seq==@sequence+1 && rev>@revision && condition=="cracked")
      @error="out_of_order";return
    end
    @renderer.call(condition)
    @world,@sequence,@revision,@condition=world,seq,rev,condition
    @record=record
    @receipt="IMAGOP2 APPLIED #{world} #{@runtime} #{seq} #{rev} #{condition} #{@hashes[condition]}\n"
    write_receipt
  rescue Errno::ENOENT
    @error="waiting"
  rescue StandardError => e
    @error=e.class.to_s
    # Bounded diagnostic, never used as a successful acknowledgement.
    File.open(File.join(@root,"error"),"wb"){|f|f.write((e.class.to_s+": "+e.message.to_s)[0,300]+"\n")}
  end
  def write_receipt
    File.open(File.join(@root,"receipt"),"wb"){|f|f.write(@receipt)}
  end
end
