# Original data-only P0 probe. Compatible with Ruby 1.9-style syntax.
class ImagoMailbox
  LIMIT = 64
  attr_reader :revision, :door, :status, :io_error

  def initialize(directory)
    @directory = directory
    @revision = 0
    @door = "closed"
    @status = "ready"
    @last_input = nil
    @pending_ack = true
    @io_error = nil
  end

  def ingest(record)
    match = record && record.bytesize <= LIMIT &&
      /\AIMAGO1 ([1-9][0-9]{0,8}) (open|closed)\n\z/.match(record)
    unless match
      @status = "invalid"
      return
    end
    revision = match[1].to_i
    door = match[2]
    @status = if revision < @revision
      "stale"
    elsif revision == @revision
      door == @door ? "duplicate" : "conflict"
    elsif revision != @revision + 1
      "gap"
    else
      @revision = revision
      @door = door
      "applied"
    end
  end

  def acknowledgement
    "IMAGO1 #{@revision} #{@door} #{@status}\n"
  end

  # One trusted host publisher; no directory scans or payload-defined paths.
  # The guest may be unable to create/read/write this directory in libretro.
  def poll
    @io_error = nil
    Dir.mkdir(@directory) unless File.directory?(@directory)
    begin
      record = File.open(File.join(@directory, "command"), "rb") { |f| f.read(LIMIT + 1) || "" }
      if record != @last_input
        ingest(record)
        @last_input = record
        @pending_ack = true
      end
    rescue Errno::ENOENT
      @last_input = nil
    end
    if @pending_ack
      # WASI rename is copy/delete in the pinned core, not atomic.
      # Host accepts only an exact complete newline-terminated record.
      File.open(File.join(@directory, "ack"), "wb") { |f| f.write(acknowledgement) }
      @pending_ack = false
    end
  rescue StandardError => e
    @io_error = e.class.to_s
  end
end
