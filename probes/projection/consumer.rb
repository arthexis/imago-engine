# Ruby 1.9-compatible data-only guest projection consumer.
# Reviewed asset bytes are embedded by the fixture builder; no code from wire.
class ImagoProjection
  attr_reader :sequence, :revision, :condition, :error
  def initialize(directory, runtime, entity, asset, digest, renderer)
    raise ArgumentError unless /\A[0-9a-f]{32}\z/.match(runtime) &&
      /\A[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}\z/.match(entity)
    @directory, @runtime, @entity = directory, runtime, entity
    @asset, @digest, @renderer = asset, digest, renderer
    @sequence, @revision, @condition = 0, 0, "intact"
    @receipt = nil
    @error = nil
    Dir.mkdir(directory) unless File.directory?(directory)
    File.open(File.join(directory,"ready"),"wb") {|f| f.write("IMAGOP1 READY #{@runtime} #{@entity} 0\n")}
  end
  def poll
    @error = nil
    record = File.open(File.join(@directory,"projection"),"rb") {|f| f.read(321)}
    m = record && record.bytesize <= 320 &&
      /\AIMAGOP1 CAST ([0-9a-f]{32}) ([1-9][0-9]{0,8}) ([1-9][0-9]{0,8}) ([a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}) ([0-9a-f]{64})\n\z/.match(record)
    unless m && m[1]==@runtime && m[4]==@entity && m[5]==@digest
      @error="invalid"; return
    end
    seq, rev = m[2].to_i, m[3].to_i
    if seq==@sequence && rev==@revision && @receipt
      # A lost receipt can be reissued, but not re-rendered.
      write_receipt
      return
    end
    unless seq==@sequence+1 && rev>@revision
      @error="out_of_order"; return
    end
    bytes=File.open(File.join(@directory,"sprite.png"),"rb") {|f| f.read(@asset.bytesize+1)}
    unless bytes==@asset
      @error="asset_mismatch"; return
    end
    # Callback returns only after the new bitmap is installed; if it fails,
    # no receipt is produced. Renderer must be idempotent for this projection.
    @renderer.call(bytes)
    @sequence, @revision, @condition=seq,rev,"cracked"
    @receipt="IMAGOP1 APPLIED #{@runtime} #{seq} #{rev} #{@entity} #{@digest}\n"
    write_receipt
  rescue Errno::ENOENT
    @error="waiting"
  rescue StandardError => e
    @error=e.class.to_s
  end
  def write_receipt
    File.open(File.join(@directory,"receipt"),"wb") {|f| f.write(@receipt)}
  end
end
